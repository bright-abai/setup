for ($i = 101; $i -le 123; $i++) {
    if ($i -eq 103) {
        continue
    }

    if ($i -eq 117) {
        continue
    }
    Write-Host "Current loop index is ${i}"
    ssh teacher@192.168.104.${i} 'chcp 65001 >nul && icacls "C:\Games" /deny "student:(OI)(CI)F"'

}