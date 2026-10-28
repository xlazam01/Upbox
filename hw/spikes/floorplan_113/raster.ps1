param($svg, $png)
$svg = (Resolve-Path $svg).Path
$html = [IO.Path]::ChangeExtension($svg, ".html")
"<html><body style='margin:0;background:#fff'><img src='$([IO.Path]::GetFileName($svg))' style='width:100%;display:block'></body></html>" | Set-Content -Encoding utf8 $html
$uri = ([Uri]$html).AbsoluteUri
& "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe" --headless --disable-gpu --hide-scrollbars "--screenshot=$png" --window-size=900,1220 $uri | Out-Null
Start-Sleep -Milliseconds 300
