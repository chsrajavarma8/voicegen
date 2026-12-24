# Voice consent and anti-impersonation rules

VoiceGen can create extra voices from recordings. A voice is personal. These rules apply to everyone who
uses or distributes this software.

## You may

- Create a voice from **your own** recordings.
- Create a voice from someone else's recordings **only with their explicit, informed permission**, preferably in
  writing, covering how the voice will be used and for how long.
- Use the 10 built-in voices under their licenses (see THIRD_PARTY_LICENSES).

## You must not

- Impersonate any real person, living or dead, or make it appear that someone said something they did not say.
- Use synthetic speech for fraud, scams, phishing, harassment, defamation, election manipulation or to bypass voice
  authentication.
- Create a voice from recordings of public figures, celebrities, broadcasts, films, songs, phone calls or videos you
  did not record yourself with consent.
- Remove or hide the fact that audio is synthetic when publishing it.
- Use OmniVoice-based voices (CC-BY-NC weights) for any commercial purpose.

## How the app enforces this

- Creating a voice requires three consent checkboxes and the speaker's name. They are stored with the voice
  (`data/voices/<id>/voice.json`) with a timestamp.
- Voices made from recordings are labelled **reference-conditioned**: the model listens to your sample each time it speaks.
  Nothing is trained, and the app never calls them "trained".
- Original recordings are never modified or deleted by the app.
- Voice creation, uploads and training are disabled in web mode.

## Label synthetic audio

When you publish generated audio, say it is AI-generated, for example: "This audio was generated with a synthetic
voice (VoiceGen)."

## Revoking consent

If a speaker withdraws consent, delete the voice on the Voice Library page (this removes the processed reference audio
and its preview) and delete the original recording from `input/` yourself.

## Reporting misuse

See SECURITY.md for how to contact the maintainers. Misuse that breaks the law should also be reported to the
relevant authorities.
