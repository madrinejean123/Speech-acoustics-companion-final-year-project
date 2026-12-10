import 'dart:async';
import 'dart:io';

import 'package:audioplayers/audioplayers.dart';

import '../api/api_client.dart';
import 'tts_service.dart';

class ApiTtsService implements TtsService {
  ApiTtsService({required this._apiClient, AudioPlayer? player})
    : _player = player ?? AudioPlayer();

  final ApiClient _apiClient;
  final AudioPlayer _player;

  File? _lastPlaybackFile;

  @override
  Future<String> enrollVoice(List<String> recordedSentencePaths) async {
    final samples = await Future.wait(
      recordedSentencePaths.map((path) => File(path).readAsBytes()),
    );
    return _apiClient.enroll(samples: samples);
  }

  @override
  Future<void> speak({required String text, required String voiceId}) async {
    final wavBytes = await _apiClient.synthesizeSpeech(
      text: text,
      voiceId: voiceId,
    );

    // audioplayers' file-based playback (DeviceFileSource) is the most
    // broadly supported path across platforms — more reliable than
    // handing it raw bytes directly.
    final previous = _lastPlaybackFile;
    final file = File(
      '${Directory.systemTemp.path}/speech_companion_tts_'
      '${DateTime.now().microsecondsSinceEpoch}.wav',
    );
    await file.writeAsBytes(wavBytes);
    _lastPlaybackFile = file;

    await _player.play(DeviceFileSource(file.path));

    if (previous != null) {
      unawaited(previous.delete().catchError((_) => previous));
    }
  }

  @override
  Future<void> stop() async {
    await _player.stop();
  }

  Future<void> dispose() async {
    await _player.dispose();
    final file = _lastPlaybackFile;
    if (file != null) {
      await file.delete().catchError((_) => file);
    }
  }
}
