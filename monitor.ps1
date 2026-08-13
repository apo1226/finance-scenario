# ==============================================================================
# Kabutan News Aggregator - Background Monitor Script (Encoding-safe Edition)
# ==============================================================================

# UTF-8 output encoding for console and file writing compatibility
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$dataFilePath = Join-Path $scriptDir "news_data.json"
$logFilePath = Join-Path $scriptDir "monitor.log"

$userAgent = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
$headers = @{ "User-Agent" = $userAgent }

# Build Japanese keywords using Unicode char codes to avoid encoding parser errors
# "Chumoku" (Attention) = 注(0x6ce8) + 目(0x76ee)
$k_chumoku = [string]([char]0x6ce8) + [char]0x76ee
# "Wadaikabu" (Topic Stock) = 話(0x8a71) + 題(0x984c) + 株(0x682a)
$k_wadaikabu = [string]([char]0x8a71) + [char]0x984c + [char]0x682a

# Logging helper
function Write-Log ($message) {
    $timestamp = (Get-Date).ToString("yyyy-MM-dd HH:mm:ss")
    $logLine = "[$timestamp] $message"
    Write-Host $logLine
    try {
        $logLine | Out-File -FilePath $logFilePath -Append -Encoding utf8
    } catch {}
}

# WinRT Toast Notification Helper
function Show-ToastNotification ($title, $message) {
    Write-Log "Sending toast notification: $title - $message"
    try {
        [Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType=WindowsRuntime] | Out-Null
        [Windows.Data.Xml.Dom.XmlDocument, Windows.Data.Xml.Dom.XmlDocument, ContentType=WindowsRuntime] | Out-Null
        
        $template = [Windows.UI.Notifications.ToastNotificationManager]::GetTemplateContent([Windows.UI.Notifications.ToastTemplateType]::ToastText02)
        $textNodes = $template.GetElementsByTagName("text")
        $textNodes.Item(0).InnerText = $title
        $textNodes.Item(1).InnerText = $message
        
        $toast = [Windows.UI.Notifications.ToastNotification]::new($template)
        $appId = "Microsoft.Windows.Shell.Run" 
        [Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier($appId).Show($toast)
    } catch {
        Write-Log "Toast notification failed: $_"
        try {
            $wshell = New-Object -ComObject WScript.Shell
            $wshell.Popup($message, 5, $title, 64) | Out-Null
        } catch {
            Write-Log "Popup fallback failed: $_"
        }
    }
}

# Clean HTML tags and decode basic entities
function Clean-HtmlText ($html) {
    if ($null -eq $html) { return "" }
    $text = $html -replace "<[^>]+>", ""
    $text = $text -replace "&nbsp;", " "
    $text = $text -replace "&lt;", "<"
    $text = $text -replace "&gt;", ">"
    $text = $text -replace "&amp;", "&"
    return $text.Trim()
}

# Extract robust article body from within <article> tag
function Get-ArticleBody ($html, $typeClass) {
    if ($html -match '(?s)<article[^>]*>(.*?)</article>') {
        $articleHtml = $Matches[1]
        $startIndex = $articleHtml.IndexOf("class=""$typeClass""")
        if ($startIndex -ge 0) {
            $tagEndIndex = $articleHtml.IndexOf(">", $startIndex)
            if ($tagEndIndex -ge 0) {
                return $articleHtml.Substring($tagEndIndex + 1)
            }
        }
    }
    return $null
}

# Parse Morning News
function Parse-MorningNews ($html, $url) {
    $dateStr = ""
    if ($html -match 'class="s_news_date"\s+datetime="([^"]+)"') {
        $dateStr = $Matches[1]
    } else {
        $dateStr = (Get-Date).ToString("yyyy-MM-ddTHH:mm:ss+09:00")
    }
    
    $title = ""
    if ($html -match '<h1>(.*?)</h1>') {
        $title = Clean-HtmlText $Matches[1]
    }

    $bodyText = Get-ArticleBody $html "body"
    if ($null -ne $bodyText) {
        $rawLines = $bodyText -split "<br\s*/?>" -split "`n"
        $stocks = @()
        $currentCategory = "Others"
        $currentStock = $null
        
        $pattern_category = "$([char]0x3010)(.*?)$([char]0x3011)"  # 【(.*?)】
        $pattern_stock = "^([$([char]0x2605)]+)\s*(.*?)\s*<(\d{4})>\s*\[(.*?)\]" # ^(★+)...
        
        foreach ($rawLine in $rawLines) {
            $line = Clean-HtmlText $rawLine
            if ($line -eq "") { continue }
            
            if ($line -match $pattern_category) {
                if ($null -ne $Matches[1]) {
                    $currentCategory = $Matches[1].Trim()
                }
                if ($null -ne $currentStock) {
                    if ($currentStock.stars -ne "") { $stocks += $currentStock }
                    $currentStock = $null
                }
                continue
            }
            
            if ($line -match $pattern_stock) {
                if ($Matches.Count -ge 5) {
                    if ($null -ne $currentStock) {
                        if ($currentStock.stars -ne "") { $stocks += $currentStock }
                    }
                    $currentStock = [PSCustomObject]@{
                        code     = $Matches[3]
                        name     = $Matches[2].Trim()
                        market   = $Matches[4].Trim()
                        stars    = $Matches[1]
                        category = $currentCategory
                        content  = ""
                    }
                }
            } elseif ($null -ne $currentStock) {
                if ($currentStock.content -eq "") {
                    $currentStock.content = $line
                } else {
                    $currentStock.content += " " + $line
                }
            }
        }
        if ($null -ne $currentStock) {
            if ($currentStock.stars -ne "") { $stocks += $currentStock }
        }
        
        return [PSCustomObject]@{
            id    = if ($url -match 'b=(n\d+)') { $Matches[1] } else { "morning_" + (Get-Date).Ticks }
            title = $title
            url   = $url
            date  = $dateStr
            type  = "morning"
            stocks = $stocks
        }
    }
    return $null
}

# Parse Weekly Digest News
function Parse-DigestNews ($html, $url) {
    $dateStr = ""
    if ($html -match 'class="s_news_date"\s+datetime="([^"]+)"') {
        $dateStr = $Matches[1]
    } else {
        $dateStr = (Get-Date).ToString("yyyy-MM-ddTHH:mm:ss+09:00")
    }
    
    $title = ""
    if ($html -match '<h1>(.*?)</h1>') {
        $title = Clean-HtmlText $Matches[1]
    }

    $bodyText = Get-ArticleBody $html "mono"
    if ($null -ne $bodyText) {
        $rawLines = $bodyText -split "<br\s*/?>" -split "`n"
        $stocks = @()
        $currentCategory = "Digest"
        
        $char_bullet = [char]0x30fb # ・
        $char_dash = [char]0x2500   # ─
        $char_paren_l = [char]0xff08 # （
        $char_paren_r = [char]0xff09 # ）
        
        $pattern_category_half = "^\s*\(([^)]+)\)\s*(.*?)$"
        $pattern_category_full = "^\s*" + $char_paren_l + "(.*?)" + $char_paren_r + "\s*(.*?)$"
        $pattern_stock = "^\s*" + $char_bullet + "\s*<(\d{4})>\s*(.*?)\s*[" + $char_dash + "]+\s*(.*)$"
        
        foreach ($rawLine in $rawLines) {
            $line = Clean-HtmlText $rawLine
            if ($line -eq "") { continue }
            
            if ($line -match $pattern_category_half) {
                if ($null -ne $Matches[2]) { $currentCategory = $Matches[2].Trim() }
                continue
            }
            if ($line -match $pattern_category_full) {
                if ($null -ne $Matches[2]) { $currentCategory = $Matches[2].Trim() }
                continue
            }
            
            if ($line -match $pattern_stock) {
                if ($Matches.Count -ge 4) {
                    $stocks += [PSCustomObject]@{
                        code     = $Matches[1]
                        name     = $Matches[2].Trim()
                        market   = ""
                        stars    = ""
                        category = $currentCategory
                        content  = $Matches[3].Trim()
                    }
                }
            }
        }
        
        return [PSCustomObject]@{
            id    = if ($url -match 'b=(n\d+)') { $Matches[1] } else { "digest_" + (Get-Date).Ticks }
            title = $title
            url   = $url
            date  = $dateStr
            type  = "digest"
            stocks = $stocks
        }
    }
    return $null
}

# Fetch page safely
function Fetch-Html ($url) {
    try {
        $response = Invoke-WebRequest -Uri $url -Headers $headers -UseBasicParsing -TimeoutSec 15
        return $response.Content
    } catch {
        Write-Log "Failed to fetch $($url) - $($_.Exception.Message)"
        return $null
    }
}

# Read news database file
function Read-DataStore {
    if (Test-Path $dataFilePath) {
        try {
            $jsonText = [System.IO.File]::ReadAllText($dataFilePath, [System.Text.Encoding]::UTF8)
            return ConvertFrom-Json $jsonText
        } catch {
            Write-Log "Failed to parse data store JSON: $_"
        }
    }
    return [PSCustomObject]@{
        last_updated = ""
        news_list = @()
    }
}

# Write news database file (BOM-less UTF-8)
function Write-DataStore ($data) {
    try {
        $data.last_updated = (Get-Date).ToString("yyyy-MM-ddTHH:mm:ss+09:00")
        $jsonText = ConvertTo-Json -InputObject $data -Depth 10
        [System.IO.File]::WriteAllText($dataFilePath, $jsonText, [System.Text.Encoding]::UTF8)
        Write-Log "Successfully updated data store."
    } catch {
        Write-Log "Failed to write data store: $_"
    }
}

# Check for new articles on marketnews index page
function Check-NewArticles {
    Write-Log "Checking for new articles..."
    $indexUrl = "https://kabutan.jp/news/marketnews/"
    $html = Fetch-Html $indexUrl
    if ($null -eq $html) { return }
    
    # Load existing datastore to check IDs
    $db = Read-DataStore
    $existingIds = @{}
    if ($db.news_list) {
        foreach ($news in $db.news_list) {
            $existingIds[$news.id] = $true
        }
    }
    
    # Scan for news links
    $matches_links = [regex]::Matches($html, 'href="/news/marketnews/\??&?b=(n\d{12})"[^>]*>(.*?)</a>')
    
    $foundNew = $false
    
    foreach ($m in $matches_links) {
        $newsId = $m.Groups[1].Value
        $title = Clean-HtmlText $m.Groups[2].Value
        
        $isTarget = $false
        $type = ""
        
        # Check target type using Unicode-constructed keywords to avoid encoding errors
        if ($title -like "*$k_chumoku*") {
            $isTarget = $true
            $type = "morning"
        } elseif ($title -like "*$k_wadaikabu*") {
            $isTarget = $true
            $type = "digest"
        }
        
        if ($isTarget -and -not $existingIds.ContainsKey($newsId)) {
            Write-Log "New target article detected: ID = $newsId, Title = $title"
            $articleUrl = "https://kabutan.jp/news/marketnews/?b=$newsId"
            
            $articleHtml = Fetch-Html $articleUrl
            if ($null -ne $articleHtml) {
                $newsObject = $null
                if ($type -eq "morning") {
                    $newsObject = Parse-MorningNews $articleHtml $articleUrl
                } elseif ($type -eq "digest") {
                    $newsObject = Parse-DigestNews $articleHtml $articleUrl
                }
                
                if ($null -ne $newsObject -and $newsObject.stocks.Count -gt 0) {
                    if ($null -eq $db.news_list) {
                        $db.news_list = @($newsObject)
                    } else {
                        $db.news_list = @($newsObject) + $db.news_list
                    }
                    $foundNew = $true
                    Write-Log "Successfully parsed and aggregated article: $title"
                    
                    # Send toast notification in English to avoid display encoding errors
                    $notifyTitle = "Kabutan News Aggregator"
                    $notifyMsg = "New summary added: $title (Stocks: $($newsObject.stocks.Count))"
                    Show-ToastNotification $notifyTitle $notifyMsg
                } else {
                    Write-Log "Failed to parse article detail or no stocks found."
                }
            }
        }
    }
    
    if ($foundNew) {
        Write-DataStore $db
    } else {
        Write-Log "No new target articles detected."
    }
}

# Main polling loop
function Start-Monitor {
    Write-Log "Starting Kabutan News Aggregator Monitor."
    Show-ToastNotification "Kabutan News Aggregator" "Background monitor script started."
    
    # Check on startup
    Check-NewArticles
    
    while ($true) {
        $now = Get-Date
        $day = $now.DayOfWeek
        $hour = $now.Hour
        $min = $now.Minute
        
        $sleepSeconds = 3600
        $isActiveWindow = $false
        
        # Check active window logic:
        # Weekdays: 7:30 to 8:00
        # Saturday: 8:50 to 9:30
        if ($day -ne "Sunday") {
            if ($day -eq "Saturday") {
                if (($hour -eq 8 -and $min -ge 50) -or ($hour -eq 9 -and $min -le 30)) {
                    $isActiveWindow = $true
                }
            } else {
                if ($hour -eq 7 -and $min -ge 30 -and $min -le 59) {
                    $isActiveWindow = $true
                }
            }
        }
        
        if ($isActiveWindow) {
            Write-Log "Active window detected. Setting interval to 2 minutes."
            $sleepSeconds = 120
        } else {
            $sleepSeconds = 3600
        }
        
        Write-Log "Sleeping for $sleepSeconds seconds..."
        Start-Sleep -Seconds $sleepSeconds
        
        try {
            Check-NewArticles
        } catch {
            Write-Log "Error occurred during check: $_"
        }
    }
}

if ($args.Count -gt 0 -and $args[0] -eq "--check-now") {
    Write-Log "Manual check triggered."
    Check-NewArticles
} else {
    Start-Monitor
}
