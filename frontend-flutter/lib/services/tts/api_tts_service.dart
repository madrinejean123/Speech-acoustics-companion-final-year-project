import 'dart:async';
import 'dart:convert';
import 'dart:io';

import 'package:audioplayers/audioplayers.dart';
import 'package:flutter/foundation.dart';
import 'package:http/http.dart' as http;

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
      recordedSentencePaths.map(_readRecordedBytes),
    );
    return _apiClient.enroll(samples: samples);
  }

  // On web, `record` hands back a blob: URL instead of a real file path —
  // dart:io's File can't read that, so fetch the blob's bytes over HTTP.
  Future<List<int>> _readRecordedBytes(String path) async {
    if (kIsWeb) {
      final response = await http.get(Uri.parse(path));
      return response.bodyBytes;
    }
    return File(path).readAsBytes();
  }

  @override
  Future<void> speak({required String text, required String voiceId}) async {
    final wavBytes = await _apiClient.synthesizeSpeech(
      text: text,
      voiceId: voiceId,
    );

    if (kIsWeb) {
      // No real filesystem on web — DeviceFileSource needs a path audioplayers
      // can fetch, so hand it the audio inline as a data: URL instead.
      final dataUrl = 'data:audio/wav;base64,${base64Encode(wavBytes)}';
      await _player.play(UrlSource(dataUrl));
      return;
    }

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
