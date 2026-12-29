⚠️⚠️ **ПРАВОВОЕ УВЕДОМЛЕНИЕ — НАЗНАЧЕНИЕ И ДОПУСТИМОЕ ИСПОЛЬЗОВАНИЕ**

AutoRecord-AVSI предоставляется исключительно для ознакомительных и развлекательных целей. Программа является инструментом записи аудио- и видеопотока и сама по себе не предоставляет пользователю каких-либо прав на доступ к материалам, их воспроизведение, запись, копирование, распространение или иное использование.

Автор программы не призывает, не поощряет, не санкционирует и не одобряет нарушение законодательства, авторских и смежных прав, условий пользовательских соглашений, правил платформ или иных обязательных требований, установленных Suno, YouTube либо любыми другими сторонними сервисами. Наличие функциональной возможности записи не означает разрешения на запись конкретного материала и не является подтверждением того, что такое действие допускается соответствующим сервисом или правообладателем.

**Пользователь самостоятельно и в полном объёме отвечает за законность использования программы и полученных с её помощью материалов**, включая наличие необходимых прав, разрешений и согласий, а также за соблюдение применимого законодательства и действующих правил соответствующих платформ. До начала записи пользователь обязан самостоятельно ознакомиться с применимыми условиями использования и убедиться, что выбранный способ использования программы им не противоречит.

❗❗ **ОГРАНИЧЕНИЕ ОТВЕТСТВЕННОСТИ**

В максимально допустимой применимым законодательством степени автор программы, её разработчики и лица, участвовавшие в её создании или распространении, не несут ответственности за действия пользователя, выбранный им способ применения программы и последствия такого применения. В частности, они не отвечают за блокировку, ограничение или приостановление доступа к учётным записям пользователя, удаление материалов, предъявление претензий правообладателями или сторонними сервисами, а также за любые связанные с этим убытки, потери или иные неблагоприятные последствия, возникшие вследствие использования программы или нарушения пользователем условий сторонних сервисов.

Программа предоставляется «как есть» (AS IS), без каких-либо гарантий, явных или подразумеваемых, в пределах, допускаемых применимым законодательством. Пользователь принимает на себя риск её использования и самостоятельно оценивает возможные правовые и технические последствия.

**Используя AutoRecord-AVSI, пользователь подтверждает, что ознакомился с настоящим уведомлением и принимает на себя ответственность за соблюдение всех применимых требований.** Настоящее уведомление не ограничивает права и гарантии, которые не могут быть исключены или ограничены в соответствии с применимым законодательством.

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
