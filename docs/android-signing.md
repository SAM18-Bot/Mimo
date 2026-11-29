# Sign the Mimo Android release

The Android signing kit contains the release build of `com.mimo.app`. Extract the ZIP and check `Mimo-unsigned.apk` against the included `SHA256SUMS.txt`. Use `Get-FileHash Mimo-unsigned.apk -Algorithm SHA256` in PowerShell or `sha256sum -c SHA256SUMS.txt` on Linux.

## Choose the signing identity

For an update, use the keystore that signed the existing release. For a first production release, create the identity on an owner-controlled machine with the JDK's `keytool`. Choose a strong password when prompted and keep a recoverable private backup of the keystore and its credentials.

```sh
keytool -genkeypair -storetype PKCS12 -keystore mimo-release.p12 -alias mimo-release -keyalg RSA -keysize 3072 -validity 10000
keytool -list -v -keystore mimo-release.p12 -alias mimo-release
```

Record the SHA-256 certificate fingerprint from the listing. For this PKCS12 example, the key password is the keystore password.

## Sign on your workstation

Use Android SDK Build Tools 34.0.0 or newer. From the extracted folder, with the build tools on your PATH, replace the keystore path and alias below. The tool prompts for passwords.

```sh
apksigner sign --ks "PATH-TO-RELEASE-KEYSTORE" --ks-key-alias "YOUR-ALIAS" --out Mimo-signed.apk Mimo-unsigned.apk
apksigner verify --verbose --print-certs Mimo-signed.apk
```

Check the signer certificate SHA-256 digest against your recorded release identity before distributing `Mimo-signed.apk`. You can obtain that digest by running the verify command on a trusted previously distributed APK. Android updates require a compatible signing identity. With Play App Signing, Google Play's app-signing certificate and your upload certificate may differ. Keep private keystores and passwords in owner-controlled storage.

## Sign in GitHub Actions

From the machine holding the key, use GitHub CLI with an account that can manage Actions secrets for this repository. For the first-release example above, send the base64 keystore directly to GitHub.

```powershell
[Convert]::ToBase64String([IO.File]::ReadAllBytes((Resolve-Path mimo-release.p12).Path)) | gh secret set ANDROID_KEYSTORE_BASE64 --repo SAM18-Bot/Mimo
```

On macOS or Linux the equivalent is `openssl base64 -A -in mimo-release.p12 | gh secret set ANDROID_KEYSTORE_BASE64 --repo SAM18-Bot/Mimo`. Substitute the actual filename if using an existing keystore. Enter the store password, alias and key password when each command prompts.

```sh
gh secret set KEYSTORE_PASSWORD --repo SAM18-Bot/Mimo
gh secret set KEY_ALIAS --repo SAM18-Bot/Mimo
gh secret set KEY_PASSWORD --repo SAM18-Bot/Mimo
```

Open **Actions → Publish Android downloads from a release**, select the published tag, enter its successful Android build run ID and select **production**. The workflow verifies the signature and publishes the signed APK and checksum on that release.
