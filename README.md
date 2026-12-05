# Dip Web Cam

Use an Android phone as a webcam for a Windows PC.

## Download
Open the **Actions** tab, pick the latest successful "Build APK and EXE" run, and download
`DipWebCam-apk` and `DipWebCam-windows` from **Artifacts** (GitHub login needed). Unzip them.

## One-time setup
1. **PC:** install [OBS Studio](https://obsproject.com/). It provides the virtual camera that
   browsers and apps see. OBS does not need to be running (if the camera is not listed, open OBS,
   press *Start Virtual Camera* once, then *Stop*, and close OBS).
2. **PC:** run `DipWebCam.exe`. It is unsigned, so SmartScreen may warn (*More info > Run anyway*).
   Allow it on private networks if the firewall asks.
3. **Phone:** install the APK (allow "install unknown apps") and allow camera access.

## Connect (same Wi-Fi)
1. Open the app on the phone. It shows an IP and a 6-digit PIN.
2. On the PC press **Find phone**, type the PIN, press **Connect**.
3. In Chrome, Edge, Firefox, Zoom, Teams and so on, choose **OBS Virtual Camera**.
   Restart the browser or app if it was already open.

## Connect by USB
Enable USB debugging on the phone, install Android platform-tools on the PC, then run
`adb forward tcp:8088 tcp:8088` and use `127.0.0.1` as the phone IP.

## Limits
- Video only, no microphone.
- Keep the phone app open and the screen on.
- The stream is **not encrypted**. The PIN stops casual access, but use trusted networks only.
- Apps that block virtual cameras will not list it.
- The APK is a debug build. To update, you may need to uninstall the old one first.
- The EXE bundles [pyvirtualcam](https://github.com/letmaik/pyvirtualcam) (GPL-2.0); follow its
  license if you redistribute the EXE.
