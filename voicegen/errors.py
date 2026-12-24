"""Structured, user-facing errors.

Every error the app shows has: a stable ``code``, a short ``title``, a ``category``, a ``description`` of what
happened, the likely ``reason``, a ``solution`` the user can try, and optional ``technical`` details for bug
reports. The API returns them as ``{"error": {...}, "detail": "<description>"}`` so the UI can render a
complete error card with a "Copy details" button.

Never put the user's text, file contents, tokens or passwords into these fields.
"""

from __future__ import annotations

from dataclasses import dataclass, field

CATEGORIES = {
    "input": "Input",
    "language": "Language",
    "voice": "Voice",
    "model": "Model",
    "engine": "Speech engine",
    "audio": "Audio",
    "export": "File export",
    "storage": "Storage",
    "permission": "Permissions",
    "network": "Network",
    "config": "Configuration",
    "dependency": "Missing component",
    "backend": "Backend",
    "internal": "Internal",
}


@dataclass
class ErrorInfo:
    code: str
    title: str
    description: str
    category: str = "internal"
    reason: str = ""
    solution: str = ""
    technical: str = ""
    status: int = 400
    recoverable: bool = True
    extra: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "code": self.code,
            "title": self.title,
            "category": self.category,
            "category_label": CATEGORIES.get(self.category, self.category.title()),
            "description": self.description,
            "reason": self.reason,
            "solution": self.solution,
            "technical": self.technical,
            "recoverable": self.recoverable,
            **self.extra,
        }


class AppError(Exception):
    """An error with everything the UI needs to explain it."""

    def __init__(
        self,
        code: str,
        title: str,
        description: str,
        *,
        category: str = "internal",
        reason: str = "",
        solution: str = "",
        technical: str = "",
        status: int = 400,
        recoverable: bool = True,
        **extra,
    ):
        super().__init__(description)
        self.info = ErrorInfo(
            code, title, description, category, reason, solution, technical, status, recoverable, extra
        )

    @property
    def status(self) -> int:
        return self.info.status

    def to_dict(self) -> dict:
        return self.info.to_dict()


def technical_of(exc: BaseException) -> str:
    """Exception class + message, trimmed. Safe to show: messages never contain user text by design."""
    msg = str(exc).strip()
    if len(msg) > 600:
        msg = msg[:600] + "…"
    return f"{exc.__class__.__name__}: {msg}" if msg else exc.__class__.__name__


# ----------------------------------------------------------------- factories
def empty_text() -> AppError:
    return AppError(
        "TEXT_EMPTY",
        "There is no text to speak",
        "The text box is empty or contains only spaces.",
        category="input",
        reason="Generation needs at least one word.",
        solution="Type or paste some text, then press Generate again.",
    )


def text_too_long(n: int, limit: int) -> AppError:
    return AppError(
        "TEXT_TOO_LONG",
        "The text is too long",
        f"The text has {n:,} characters; the limit is {limit:,}.",
        category="input",
        reason="Very long texts are limited so a single job cannot run for hours or fill the disk.",
        solution="Split the text into parts and generate them one after another.",
    )


def bad_parameter(name: str, message: str) -> AppError:
    return AppError(
        "BAD_PARAMETER",
        "A setting is out of range",
        message,
        category="input",
        reason=f"The value for '{name}' is outside the range the engine accepts.",
        solution="Move the slider back into range or reset the voice settings.",
    )


def unsupported_text(messages: list[str]) -> AppError:
    return AppError(
        "TEXT_UNSUPPORTED",
        "This text cannot be read by the selected voice",
        " ".join(messages),
        category="language",
        reason="The text contains a writing system (script) that the chosen voice was not trained on. "
        "Speaking it anyway would produce wrong or garbled audio.",
        solution="Choose a language and voice that match the text (see the Flags section to add "
        "voices for more languages), or remove the unsupported characters.",
    )


def unknown_voice(voice_id: str) -> AppError:
    return AppError(
        "VOICE_NOT_FOUND",
        "Voice not found",
        f"The voice '{voice_id}' does not exist.",
        category="voice",
        status=404,
        reason="It may have been deleted, or its model was removed.",
        solution="Pick another voice. If you deleted a custom voice, create it again in Voice Studio.",
    )


def unsupported_language(code: str, supported: list[str]) -> AppError:
    return AppError(
        "LANGUAGE_UNSUPPORTED",
        "Language not supported",
        f"The language code '{code}' is not supported by any installed voice.",
        category="language",
        reason="No installed voice speaks this language.",
        solution="Open the Flags section, find the language and download a voice for it. "
        f"Installed languages: {', '.join(supported) or 'none'}.",
    )


def voice_language_mismatch(voice_name: str, language: str, voice_langs: list[str]) -> AppError:
    return AppError(
        "VOICE_LANGUAGE_MISMATCH",
        "This voice does not speak the selected language",
        f"'{voice_name}' cannot speak {language}. It supports: {', '.join(voice_langs)}.",
        category="language",
        reason="Each voice was trained on specific languages only.",
        solution="Choose a voice listed for this language, or change the language.",
    )


def model_missing(name: str, how: str) -> AppError:
    return AppError(
        "MODEL_MISSING",
        "The voice model is not installed",
        f"The model '{name}' needed by this voice is not on this computer.",
        category="model",
        status=409,
        reason="It is an optional download, or its files were deleted or damaged.",
        solution=how,
    )


def model_load_failed(name: str, exc: BaseException) -> AppError:
    return AppError(
        "MODEL_LOAD_FAILED",
        "The voice model could not be loaded",
        f"VoiceGen found the model '{name}' but could not open it.",
        category="engine",
        status=500,
        reason="The file may be damaged (for example an interrupted download), or there is not enough free memory.",
        solution="Close other programs and try again. If it keeps failing, remove the voice in the "
        "Flags section and download it again, or reinstall VoiceGen.",
        technical=technical_of(exc),
    )


def engine_failed(exc: BaseException) -> AppError:
    return AppError(
        "ENGINE_FAILED",
        "Speech generation failed",
        "The speech engine stopped with an error while generating audio.",
        category="engine",
        status=500,
        reason="Usually caused by an unusual character sequence, low memory or a damaged model.",
        solution="Try again with shorter text or another voice. If it keeps happening, copy the "
        "details below into a GitHub issue.",
        technical=technical_of(exc),
    )


def silent_output() -> AppError:
    return AppError(
        "AUDIO_SILENT",
        "The voice produced only silence",
        "The engine finished, but the result contained no audible speech, so nothing was saved.",
        category="audio",
        reason="The text may consist only of symbols, or the volume is set to 0.",
        solution="Check the text and the Volume setting, then try again.",
    )


def export_failed(fmt: str, exc: BaseException) -> AppError:
    perm = isinstance(exc, PermissionError)
    return AppError(
        "EXPORT_PERMISSION" if perm else "EXPORT_FAILED",
        "No permission to save the audio file" if perm else f"Could not save the {fmt.upper()} file",
        f"Writing the {fmt.upper()} file failed.",
        category="permission" if perm else "export",
        status=500,
        reason="The output folder is read-only, the disk is full, or another program (for example "
        "an antivirus scan or a media player) is locking the file."
        if not perm
        else "Windows refused write access to the output folder.",
        solution="Free some disk space and close programs that use the output folder, then try "
        "again. The output folder is listed in Errors → System information.",
        technical=technical_of(exc),
    )


def storage_failed(what: str, exc: BaseException) -> AppError:
    perm = isinstance(exc, PermissionError)
    return AppError(
        "STORAGE_PERMISSION" if perm else "STORAGE_FAILED",
        f"Could not save {what}",
        f"VoiceGen could not write {what} to disk.",
        category="permission" if perm else "storage",
        status=500,
        reason="The data folder is read-only, the disk is full, or the file is locked by another "
        "program (for example cloud-sync or antivirus software).",
        solution="Free some disk space and make sure the data folder shown in Errors → System information "
        "is writable, then try again.",
        technical=technical_of(exc),
    )


def network_failed(what: str, exc: BaseException) -> AppError:
    return AppError(
        "NETWORK_FAILED",
        "Download failed",
        f"VoiceGen could not download {what}.",
        category="network",
        status=502,
        reason="There is no internet connection, a firewall or proxy blocks huggingface.co, or the "
        "server is temporarily unavailable.",
        solution="Check your connection and try again. Partial downloads resume where they stopped.",
        technical=technical_of(exc),
    )


def checksum_failed(what: str, exc: BaseException) -> AppError:
    return AppError(
        "CHECKSUM_FAILED",
        "Downloaded file is damaged",
        f"The downloaded file for {what} did not match its expected checksum and was deleted.",
        category="network",
        status=502,
        reason="The download was corrupted in transit, or a proxy changed the content.",
        solution="Try the download again.",
        technical=technical_of(exc),
    )


def not_found(what: str) -> AppError:
    return AppError(
        "NOT_FOUND",
        f"{what} not found",
        f"{what} does not exist or was already deleted.",
        category="storage",
        status=404,
        reason="It may have been removed in another window.",
        solution="Refresh the page.",
    )


def disabled_in_web_mode(feature: str) -> AppError:
    return AppError(
        "WEB_MODE_DISABLED",
        f"{feature} is disabled",
        f"{feature} is turned off in web mode.",
        category="config",
        status=403,
        reason="This server runs in web mode (VOICEGEN_WEB_MODE=true), which disables changes.",
        solution="Run VoiceGen locally (the desktop app) to use this feature.",
    )


def rate_limited(limit: int, retry: int) -> AppError:
    return AppError(
        "RATE_LIMITED",
        "Too many requests",
        f"Web mode allows {limit} requests per minute.",
        category="config",
        status=429,
        reason="The rate limit protects a shared server.",
        solution=f"Wait {retry} seconds and try again.",
        retry_after=retry,
    )


def internal(exc: BaseException) -> AppError:
    return AppError(
        "INTERNAL_ERROR",
        "Something went wrong",
        "An unexpected error occurred. Your data is safe; nothing was deleted.",
        category="internal",
        status=500,
        reason="This is probably a bug in VoiceGen.",
        solution="Try again. If it keeps happening, copy the details and open an issue on GitHub "
        "(https://github.com/chsrajavarma8/voicegen/issues).",
        technical=technical_of(exc),
    )
