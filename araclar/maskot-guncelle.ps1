# Maskot Güncelle: dist klasöründeki en yeni Maskot.exe'yi kurulu olanın yerine koyar ve maskotu yeniden açar.
# Masaüstü kısayolunu kurmak için:  powershell -ExecutionPolicy Bypass -File araclar\maskot-guncelle.ps1 -KisayolKur
param(
    [string]$Hedef,          # güncellenecek exe (boşsa: çalışan maskot, açılış kaydı, İndirilenler)
    [switch]$KisayolKur,
    [switch]$Sorma,          # onay ve bilgi pencereleri çıkmasın (deneme için)
    [switch]$Baslatma        # bitince maskotu açma (deneme için)
)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Windows.Forms
$repo = Split-Path $PSScriptRoot -Parent

function Show-Info([string]$metin, [string]$simge = 'Information') {
    if ($Sorma) { Write-Output $metin; return }
    [void][System.Windows.Forms.MessageBox]::Show($metin, 'Maskot Güncelle', 'OK', $simge)
}

if ($KisayolKur) {
    $lnk = Join-Path ([Environment]::GetFolderPath('Desktop')) 'Maskot Güncelle.lnk'
    $k = (New-Object -ComObject WScript.Shell).CreateShortcut($lnk)
    $k.TargetPath = "$env:SystemRoot\System32\WindowsPowerShell\v1.0\powershell.exe"
    $k.Arguments = "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$PSCommandPath`""
    $k.IconLocation = Join-Path $repo 'maskot.ico'
    $k.WorkingDirectory = $repo
    $k.Description = 'En yeni maskot derlemesini kurar'
    $k.Save()
    Write-Output "Kısayol kuruldu: $lnk"
    return
}

try {
    # en yeni derleme: dist\<sürüm>\Maskot.exe
    $yeni = Get-ChildItem (Join-Path $repo 'dist') -Directory |
        Where-Object { $_.Name -match '^\d+(\.\d+)+$' -and (Test-Path (Join-Path $_.FullName 'Maskot.exe')) } |
        Sort-Object { [version]$_.Name } | Select-Object -Last 1
    if (-not $yeni) { Show-Info 'dist klasöründe derlenmiş Maskot.exe bulunamadı.' 'Warning'; return }
    $kaynak = Join-Path $yeni.FullName 'Maskot.exe'

    if (-not $Hedef) {
        $Hedef = Get-Process Maskot -ErrorAction SilentlyContinue | Where-Object { $_.Path } |
            Select-Object -First 1 -ExpandProperty Path
    }
    if (-not $Hedef) {
        $kayit = (Get-ItemProperty 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Run' -ErrorAction SilentlyContinue).AgMaskotu
        if ($kayit) { $Hedef = $kayit.Trim('"') }
    }
    if (-not $Hedef) {
        $Hedef = Join-Path (New-Object -ComObject Shell.Application).Namespace('shell:Downloads').Self.Path 'Maskot.exe'
    }
    $calisan = @(Get-Process Maskot -ErrorAction SilentlyContinue | Where-Object { $_.Path -eq $Hedef })

    if ((Test-Path $Hedef) -and (Get-FileHash $Hedef).Hash -eq (Get-FileHash $kaynak).Hash) {
        if (-not $calisan -and -not $Baslatma) { Start-Process $Hedef }
        Show-Info "Maskot zaten güncel ($($yeni.Name))."
        return
    }
    if (-not $Sorma) {
        $soru = "Maskot $($yeni.Name) kurulsun mu?`n`n$Hedef yenisiyle değiştirilir ve maskot yeniden açılır. " +
            "Kişilerin ve ayarların korunur.`n`nMaskotun şu an arkadaşındaysa ya da dosya taşıyorsa önce bitmesini bekle."
        if ([System.Windows.Forms.MessageBox]::Show($soru, 'Maskot Güncelle', 'YesNo', 'Question') -ne 'Yes') { return }
    }

    # önce yanına kopyala: kopya yarım kalırsa eski sürüm yerinde durur
    Copy-Item $kaynak "$Hedef.yeni" -Force
    if ($calisan) {
        $calisan | Stop-Process -Force -ErrorAction SilentlyContinue
        $calisan | Wait-Process -Timeout 15 -ErrorAction SilentlyContinue
    }
    $eski = "$Hedef.eski"
    if (Test-Path $Hedef) { Move-Item $Hedef $eski -Force }
    try { Move-Item "$Hedef.yeni" $Hedef }
    catch { if (Test-Path $eski) { Move-Item $eski $Hedef -Force }; throw }
    Remove-Item $eski -Force -ErrorAction SilentlyContinue
    if (-not $Baslatma) { Start-Process $Hedef }
    Show-Info "Maskot $($yeni.Name) kuruldu."
}
catch {
    Show-Info "Güncellenemedi, eski sürüm yerinde duruyor:`n$($_.Exception.Message)" 'Error'
    exit 1
}
