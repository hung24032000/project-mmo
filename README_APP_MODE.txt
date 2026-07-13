TikTok Chest Tool - App Mode
============================

Open app:
  Double click start_tiktok_chest_app.vbs

What it does:
  - Starts server in the background
  - Waits for server startup
  - Starts one hidden worker for each ADB device in "device" state
  - Opens dashboard in your browser

Stop app:
  Double click stop_tiktok_chest_app.vbs

Notes:
  - Keep Python and ADB available in PATH.
  - Keep ANDROID_DEVICE_ID empty in .env when using multiple devices.
  - If no device starts, run "adb devices" once and allow USB debugging on the phone.
