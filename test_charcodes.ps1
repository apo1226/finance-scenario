# UTF-8 output encoding for console
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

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

$bodyText2 = Get-ArticleBody $html2 "mono"
if ($null -ne $bodyText2) {
    $rawLines = $bodyText2 -split "<br\s*/?>" -split "`n"
    foreach ($rline in $rawLines) {
        $line = Clean-HtmlText $rline
        if ($line -eq "") { continue }
        # Line 3 (or the one containing 6998)
        if ($line -match '6998') {
            Write-Host "Analyzing line: '$line'"
            $chars = $line.ToCharArray()
            for ($i=0; $i -lt $chars.Count; $i++) {
                Write-Host ("Char [{0}]: '{1}' (U+{2:X4})" -f $i, $chars[$i], [int]$chars[$i])
            }
        }
    }
}
