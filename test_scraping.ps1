$url = "https://kabutan.jp/news/marketnews/?b=n202608080159"
$headers = @{
    "User-Agent" = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
}

# UTF-8 output encoding for console
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

Write-Host "Fetching URL: $url"
try {
    $response = Invoke-WebRequest -Uri $url -Headers $headers -UseBasicParsing
    $html = $response.Content
    Write-Host "HTML Length: $($html.Length)"
    
    $html | Out-File -FilePath "temp_page2.html" -Encoding utf8
    Write-Host "Saved to temp_page2.html"
    
} catch {
    Write-Host "Error: $_"
}
