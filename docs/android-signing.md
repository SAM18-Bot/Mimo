# Sign the Mimo Android release

The Android signing kit contains the release build of `com.mimo.app`. Extract the ZIP and check `Mimo-unsigned.apk` against the included `SHA256SUMS.txt`. Use `Get-FileHash Mimo-unsigned.apk -Algorithm SHA256` in PowerShell or `sha256sum -c SHA256SUMS.txt` on Linux.

Use Android SDK Build Tools 34.0.0 or newer. From the extracted folder, with the build tools on your PATH, replace the keystore path and alias below. The tool prompts for passwords.

```sh
apksigner sign --ks "PATH-TO-RELEASE-KEYSTORE" --ks-key-alias "YOUR-ALIAS" --out Mimo-signed.apk Mimo-unsigned.apk
apksigner verify --verbose --print-certs Mimo-signed.apk
```

Check the signer certificate SHA-256 digest against your recorded release identity before distributing `Mimo-signed.apk`. You can obtain that digest by running the verify command on a trusted previously distributed APK. Android updates require a compatible signing identity. With Play App Signing, Google Play's app-signing certificate and your upload certificate may differ. Keep private keystores and passwords in owner-controlled storage.
