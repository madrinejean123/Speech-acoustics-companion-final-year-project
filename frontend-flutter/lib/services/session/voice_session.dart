/// Holds the enrolled voice_id for the lifetime of the app process.
///
/// In-memory only (no persistence across restarts) — there's no local
/// storage dependency in this project yet. Good enough for one session;
/// revisit with shared_preferences if the voice needs to survive a
/// restart without re-enrolling.
class VoiceSession {
  VoiceSession._();

  static String? voiceId;
}
