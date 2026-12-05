# Dip Web Cam

Use an Android phone as a webcam for a Windows PC.

## Download
Open the **Actions** tab, pick the latest successful "Build APK and EXE" run, and download
`DipWebCam-apk` and `DipWebCam-windows` from **Artifacts** (GitHub login needed). Unzip them.

## One-time setup
1. **PC (64-bit Windows):** run `DipWebCam-Setup.exe` and accept the administrator prompt. It installs
   the app and a virtual camera named **Dip Web Cam**. OBS is not needed. The installer is unsigned,
   so SmartScreen may warn (*More info > Run anyway*).
2. **Phone:** install the APK (allow "install unknown apps") and allow camera access.

## Connect by QR
Phone and PC on the same hotspot or Wi-Fi: press **Connect by QR** on the PC, point the phone app's
camera at the code, and tap **Connect** on the phone.

## No router needed: phone hotspot
1. On the phone, open Dip Web Cam, press **Hotspot** and turn the hotspot on.
2. On the PC, join that hotspot (the PC needs Wi-Fi).
3. Return to the phone app, then press **Find phone** on the PC.

Video goes directly from phone to PC. Other PC programs may use your mobile data while joined, so
mark the network as *metered* in Windows. No Wi-Fi on the PC? Turn on **USB tethering** instead.

## Copy and paste
**Copy IP**, **Copy PIN** and **Share** are on the phone. **Share** sends both; copy that message on
the PC and press **Paste** to fill both boxes. Getting text to the PC needs a shared clipboard or a
messaging app (usually internet too). Otherwise use **Find phone** and type the PIN.

## Connect (hotspot or same Wi-Fi)
1. Open the app on the phone. It shows an IP and a 6-digit PIN.
2. On the PC press **Find phone**, type the PIN, press **Connect**.
3. In Chrome, Edge, Firefox, Zoom, Teams and so on, choose **Dip Web Cam**.
   Restart the browser or app if it was already open.

## Connect by USB
1. On the phone, turn on **Developer options** (tap *Build number* 7 times in *About phone*), then
   enable **USB debugging**.
2. Plug in the cable, open the phone app, press **Connect by USB** on the PC and tap **Allow** on the phone.
3. Enter the PIN once if asked.

The first time, the PC app downloads Google's platform-tools (needs internet).

## Not connected?
Keep the phone app on screen, put both on the same network, turn off VPNs, or use USB.

## Phone microphone
Windows needs a virtual audio driver to treat the sound as a microphone. It is not bundled: install
[VB-CABLE](https://vb-audio.com/Cable/) (donationware), restart the PC, tick **Phone microphone**,
and choose **CABLE Output** as the microphone in your app. Allow microphone access on the phone.

## Phone to phone
Put both phones on the same Wi-Fi or one phone's hotspot and open the app on both. On one, tap
**View phone** and type the other's IP and PIN. Do the same on the other for two-way viewing.
Use headphones, or keep the phones apart, to avoid echo.

## Orange or patterned picture
Keep the PC app open: it shows "Phone not connected" until video arrives. If the PC app shows your
video but one program does not, restart that program or try a browser, and report which program.

## Limits
- Keep the phone app open and the screen on.
- The stream is **not encrypted**. The PIN stops casual access, but use trusted networks only.
- The camera is a DirectShow device. Apps that only use Media Foundation (such as the Windows
  Camera app) or that block virtual cameras will not list it.
- The driver is [Unity Capture](https://github.com/schellingb/UnityCapture) (MIT, see
  `windows/driver/LICENSE.txt`).
- The APK is a debug build. To update, you may need to uninstall the old one first.
- The EXE bundles [pyvirtualcam](https://github.com/letmaik/pyvirtualcam) (GPL-2.0); follow its
  license if you redistribute the EXE.
