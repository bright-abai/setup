for ($i = 101; $i -le 123; $i++) {
    # ssh teacher@192.168.104.${i} powershell
    # scp teacher@192.168.104.${i}:\C:\
    if ($i -eq 103) {
        continue
    }

    if ($i -eq 117) {
        continue
    }
    Write-Host "Current loop index is ${i}"
    $RemoteCmd = "`$ProgressPreference = 'SilentlyContinue'; Get-ChildItem -Path 'C:\Users\student\Downloads','C:\Users\student\Desktop' -Force -ErrorAction SilentlyContinue | Remove-Item -Recurse -Force -ErrorAction SilentlyContinue"
    $EncodedCmd = [Convert]::ToBase64String([Text.Encoding]::Unicode.GetBytes($RemoteCmd))

    ssh teacher@192.168.104.${i} "powershell -NoProfile -EncodedCommand $EncodedCmd"
}