⚠️⚠️ **Программа предназначена исключительно для развлекательных и ознакомительных целей. Её автор не преследует и не одобряет нарушение пользовательских политик, установленных конечными сервисами Suno и YouTube.**

❗❗ **Автор программы не несёт ответственности за возможную потерю или блокировку учётной записи пользователя на том или ином сервисе в связи с нарушением пользовательского соглашения.**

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
