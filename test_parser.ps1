# UTF-8 output encoding for console
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

$html1 = Get-Content -Path "temp_page.html" -Raw -Encoding utf8
$html2 = Get-Content -Path "temp_page2.html" -Raw -Encoding utf8

function Clean-HtmlText ($html) {
    if ($null -eq $html) { return "" }
    $text = $html -replace "<[^>]+>", ""
    $text = $text -replace "&nbsp;", " "
    $text = $text -replace "&lt;", "<"
    $text = $text -replace "&gt;", ">"
    $text = $text -replace "&amp;", "&"
    return $text.Trim()
}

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

function Parse-MorningNews ($html, $url) {
    $dateStr = ""
    if ($html -match 'class="s_news_date"\s+datetime="([^"]+)"') {
        $dateStr = $Matches[1]
    }
    
    $title = ""
    if ($html -match '<h1>(.*?)</h1>') {
        $title = Clean-HtmlText $Matches[1]
    }

    $bodyText = Get-ArticleBody $html "body"
    if ($null -ne $bodyText) {
        $rawLines = $bodyText -split "<br\s*/?>" -split "`n"
        
        $stocks = @()
        $currentCategory = "Other"
        $currentStock = $null
        
        $pattern_category = "$([char]0x3010)(.*?)$([char]0x3011)"
        $pattern_stock = "^([$([char]0x2605)]+)\s*(.*?)\s*<(\d{4})>\s*\[(.*?)\]"
        
        foreach ($rawLine in $rawLines) {
            $line = Clean-HtmlText $rawLine
            if ($line -eq "") { continue }
            
            if ($line -match $pattern_category) {
                if ($null -ne $Matches[1]) {
                    $currentCategory = $Matches[1].Trim()
                }
                if ($null -ne $currentStock) {
                    if ($currentStock.stars -ne "") {
                        $stocks += $currentStock
                    }
                    $currentStock = $null
                }
                continue
            }
            
            if ($line -match $pattern_stock) {
                if ($Matches.Count -ge 5) {
                    if ($null -ne $currentStock) {
                        if ($currentStock.stars -ne "") {
                            $stocks += $currentStock
                        }
                    }
                    
                    $m_stars = $Matches[1]
                    $m_name = if ($null -ne $Matches[2]) { $Matches[2].Trim() } else { "" }
                    $m_code = $Matches[3]
                    $m_market = if ($null -ne $Matches[4]) { $Matches[4].Trim() } else { "" }
                    
                    $currentStock = [PSCustomObject]@{
                        code     = $m_code
                        name     = $m_name
                        market   = $m_market
                        stars    = $m_stars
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
            if ($currentStock.stars -ne "") {
                $stocks += $currentStock
            }
        }
        
        return [PSCustomObject]@{
            title  = $title
            url    = $url
            date   = $dateStr
            type   = "morning"
            stocks = $stocks
        }
    }
    return $null
}

function Parse-DigestNews ($html, $url) {
    $dateStr = ""
    if ($html -match 'class="s_news_date"\s+datetime="([^"]+)"') {
        $dateStr = $Matches[1]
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
                if ($null -ne $Matches[2]) {
                    $currentCategory = $Matches[2].Trim()
                }
                continue
            }
            if ($line -match $pattern_category_full) {
                if ($null -ne $Matches[2]) {
                    $currentCategory = $Matches[2].Trim()
                }
                continue
            }
            
            if ($line -match $pattern_stock) {
                if ($Matches.Count -ge 4) {
                    $m_code = $Matches[1]
                    $m_name = if ($null -ne $Matches[2]) { $Matches[2].Trim() } else { "" }
                    $m_content = if ($null -ne $Matches[3]) { $Matches[3].Trim() } else { "" }
                    
                    $stocks += [PSCustomObject]@{
                        code     = $m_code
                        name     = $m_name
                        market   = ""
                        stars    = ""
                        category = $currentCategory
                        content  = $m_content
                    }
                }
            }
        }
        
        return [PSCustomObject]@{
            title  = $title
            url    = $url
            date   = $dateStr
            type   = "digest"
            stocks = $stocks
        }
    }
    return $null
}

# --- Test parsing ---
Write-Host "=== Testing Morning News Parser ==="
$result1 = Parse-MorningNews $html1 "https://kabutan.jp/news/marketnews/?b=n202608100022"
if ($null -ne $result1) {
    Write-Host "Title: $($result1.title)"
    Write-Host "Date: $($result1.date)"
    Write-Host "Total Stocks: $($result1.stocks.Count)"
}

Write-Host "`n=== Testing Digest News Parser ==="
$result2 = Parse-DigestNews $html2 "https://kabutan.jp/news/marketnews/?b=n202608080159"
if ($null -ne $result2) {
    Write-Host "Title: $($result2.title)"
    Write-Host "Date: $($result2.date)"
    Write-Host "Total Stocks: $($result2.stocks.Count)"
}
