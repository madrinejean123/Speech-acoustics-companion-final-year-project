import 'dart:async';
import 'dart:io';

import 'package:flutter/foundation.dart';
import 'package:record/record.dart';

import '../api/api_client.dart';
import 'speech_service.dart';

/// Records short chunks of microphone audio and runs them through the
/// backend's /detect (cheap, every chunk) and /transcribe (only once a
/// chunk is flagged) — not the paper's continuous 250ms-hop stream, see
/// backend-fastapi/DECISIONS.md for why that's a deliberate simplification.
class ApiSpeechService implements SpeechService {
  ApiSpeechService({required this._apiClient, AudioRecorder? recorder})
    : _recorder = recorder ?? AudioRecorder();

  static const _chunkDuration = Duration(seconds: 4);

  // 16kHz mono matches the backend's expected sample rate exactly, but
  // app/models/audio.py resamples anyway if a platform ignores this.
  static const _recordConfig = RecordConfig(
    encoder: AudioEncoder.wav,
    sampleRate: 16000,
    numChannels: 1,
  );

  final ApiClient _apiClient;
  final AudioRecorder _recorder;

  final _transcriptController = StreamController<String>.broadcast();
  final _blockDetectedController = StreamController<String>.broadcast();

  bool _listening = false;

  @override
  Stream<String> get transcriptStream => _transcriptController.stream;

  @override
  Stream<String> get blockDetectedStream => _blockDetectedController.stream;

  @override
  Future<void> startListening() async {
    if (_listening) return;
    if (!await _recorder.hasPermission()) {
      throw StateError('Microphone permission was not granted.');
    }
    _listening = true;
    unawaited(_recordNextChunk());
  }

  Future<void> _recordNextChunk() async {
    if (!_listening) return;
    await _recorder.start(_recordConfig, path: _chunkPath());
    await Future.delayed(_chunkDuration);

    if (!_listening) {
      await _recorder.stop();
      return;
    }

    final recordedPath = await _recorder.stop();
    if (recordedPath == null) {
      unawaited(_recordNextChunk());
      return;
    }
    await _processChunk(File(recordedPath));
  }

  Future<void> _processChunk(File file) async {
    try {
      final audioBytes = await file.readAsBytes();
      final detection = await _apiClient.detect(audioBytes: audioBytes);
      if (detection['flagged'] == true) {
        final transcript = await _apiClient.transcribe(
          audioBytes: audioBytes,
        );
        _transcriptController.add(transcript);
        _blockDetectedController.add(transcript);
        _listening = false;
        return;
      }
    } catch (error) {
      debugPrint('ApiSpeechService: chunk failed, continuing — $error');
    } finally {
      unawaited(file.delete().catchError((_) => file));
    }
    unawaited(_recordNextChunk());
  }

  String _chunkPath() {
    final micros = DateTime.now().microsecondsSinceEpoch;
    return '${Directory.systemTemp.path}/speech_companion_chunk_$micros.wav';
  }

  @override
  Future<void> stopListening() async {
    _listening = false;
    if (await _recorder.isRecording()) {
      await _recorder.stop();
    }
  }

  @override
  Future<void> dispose() async {
    await stopListening();
    await _recorder.dispose();
    await _transcriptController.close();
    await _blockDetectedController.close();
  }
}
