$base = "HKLM:\SOFTWARE\Policies\Google\Chrome"

# Clear existing policies to avoid conflicts
foreach ($key in "URLBlocklist", "URLAllowlist") {
    Remove-Item -Path "$base\$key" -Recurse -Force -ErrorAction SilentlyContinue
    New-Item -Path "$base\$key" -Force | Out-Null
}

# Block everything
Set-ItemProperty -Path "$base\URLBlocklist" -Name "1" -Value "*" -Type String

# Allowed domains (an entry also covers all its subdomains)
$allowedUrls = @(
    "luwo.ai"
)

$i = 1
foreach ($url in $allowedUrls) {
    Set-ItemProperty -Path "$base\URLAllowlist" -Name "$i" -Value $url -Type String
    $i++
}

Write-Host "Blocked all URLs, allowed $($allowedUrls.Count) entries." -ForegroundColor Green