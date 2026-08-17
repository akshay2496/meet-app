import subprocess

# Enable Stereo Mix via PowerShell
ps_code = '''
$device = Get-PnpDevice | Where-Object { $_.FriendlyName -like '*Stereo Mix*' }
if ($device) {
    Write-Host "Found: $($device.FriendlyName) Status: $($device.Status) Class: $($device.Class)"
    if ($device.Status -eq 'Error' -or $device.Status -eq 'Disabled') {
        Enable-PnpDevice -InstanceId $device.InstanceId -Confirm:$false
        Write-Host "Enabled Stereo Mix!"
    } else {
        Write-Host "Stereo Mix is already enabled. Status: $($device.Status)"
    }
} else {
    Write-Host "Stereo Mix not found in PnP devices"
}

$recDevices = Get-AudioDevice -List 2>$null
if ($recDevices) {
    foreach ($d in $recDevices) {
        Write-Host "$($d.Name) Input=$($d.InputChannels) Type=$($d.Type)"
    }
}
'''

result = subprocess.run(['powershell', '-Command', ps_code], capture_output=True, text=True)
print("STDOUT:", result.stdout)
if result.stderr:
    print("STDERR:", result.stderr)
