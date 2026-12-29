⚠️⚠️⚠️ **LEGAL NOTICE — PURPOSE AND PERMITTED USE** ⚠️⚠️⚠️

AutoRecord-AVSI is intended solely for informational, educational, and entertainment purposes. Its author and developers do not encourage or endorse violations of applicable laws, copyright or related rights, or the terms of service and rules of Suno, YouTube, or any other third-party service.

The Program is a technical tool only. Users are solely responsible for how they use it, for the legality of any recordings they make, and for any subsequent use of the resulting materials, including compliance with third-party rights and the terms of the relevant platforms. The availability of a recording function does not constitute permission to record or use any particular content.

❗❗❗ **LIMITATION OF LIABILITY** ❗❗❗

To the maximum extent permitted by applicable law, the author and developers of the Program shall not be liable for any consequences arising from its use, including the blocking, suspension, or restriction of user accounts, removal of content, claims by rights holders or third-party services, or any resulting losses or damages.

The Program is provided **“AS IS”**, without warranties of any kind, express or implied, to the extent permitted by applicable law. Users are responsible for assessing the risks and consequences of their actions. By using the Program, users acknowledge this notice and accept responsibility for complying with all applicable requirements.

# Auto Record — Audio/Video Stream Interceptor

Automated recorder for **Suno** tracks and **YouTube** audio/video, using a dedicated isolated Firefox instance to capture only the selected browser's audio and, for video, its screen output.

**GUI + CLI · Linux (PulseAudio/PipeWire) · Windows (WASAPI)**

**Audio:** MP3 · AAC · OGG · FLAC  
**Video:** MP4 · MKV · WebM · AVI · MOV · FLV · 3GP

<p align="center">
  <img src="ScreenShots/AVSI_00.png" width="50%">
</p>
<p align="center">
  <img src="ScreenShots/AVSI_01.png" width="50%">
</p>
<p align="center">
  <img src="ScreenShots/AVSI_02.png" width="50%">
</p>

## License

AutoRecord-AVSI is licensed under the **MIT License**. See [`LICENSE`](LICENSE).

The Linux AppImage includes the **AppImage Type-2 runtime** and its statically linked third-party components under their respective upstream licenses. These components are part of the AppImage runtime and are not relicensed as AutoRecord-AVSI code.

See [`THIRD-PARTY-NOTICES.md`](THIRD-PARTY-NOTICES.md) for the bundled runtime components, their licenses, and the external runtime dependencies used by the application.

### External dependencies

The current AppImage does **not** bundle the following runtime dependencies:

- Python 3 and Tkinter
- FFmpeg
- PulseAudio/PipeWire and related system utilities/libraries
- Firefox
- `wf-recorder` (optional, for Wayland screen recording)
- geckodriver (obtained separately at runtime)

These remain separate software components and are subject to their respective upstream licenses.

### AppImage build tool

`appimagetool` is used only during AppImage creation and is not included as application payload. Its license is therefore separate from the licenses of software actually contained in the resulting AppImage.

For details, see [`THIRD-PARTY-NOTICES.md`](THIRD-PARTY-NOTICES.md).

---

## Browser Authentication

Before recording content from **YouTube** or **Suno**, make sure you are already signed in to the relevant website in your **main Firefox profile**.

Auto Record uses an isolated copy of the Firefox profile for each recording session. Authentication must therefore be established in the main profile beforehand so that the required session data can be available to the isolated copy. Signing in through the isolated recording profile itself is not a supported way to authenticate.

If you are not signed in to the service in your main Firefox profile, the recording session may open the website without your account access, and content that requires authentication may not be available for recording.

---

Donate $5 to buy food for a cat:
<br>
USDT(ERC20): 0x8B3932c267cE58a1d9726cbbFBF7122e62D25Caf<br>
BTC(BEP20): 0x8B3932c267cE58a1d9726cbbFBF7122e62D25Caf<br>
SOL(SOL): AfGRgLwPucFAv3RXisHh5QPbxtXeX4LLWnQji3gqu1Sw<br>
