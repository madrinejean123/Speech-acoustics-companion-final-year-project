import 'dart:io';

import 'package:flutter/foundation.dart';
import 'package:flutter/material.dart';
import 'package:go_router/go_router.dart';
import 'package:record/record.dart';

import '../../../core/router/route_names.dart';
import '../../../core/theme/app_colors.dart';
import '../../../core/theme/app_text_styles.dart';
import '../../../core/widgets/app_button.dart';
import '../../../core/widgets/screen_title.dart';
import '../../../core/widgets/waveform.dart';
import '../../../services/api/api_client.dart';
import '../../../services/session/voice_session.dart';
import '../../../services/tts/api_tts_service.dart';
import '../../../services/tts/tts_service.dart';

const _sentences = [
  'The morning bus to town leaves before the market opens.',
  'She kept the receipt in case the shop asked for it back.',
  'Rain came early, so the boda riders parked under the roof.',
  'He counted the change twice before handing over the bag.',
  'The power went off just as the kettle began to whistle.',
  'They planted maize on the far side of the compound.',
  'Every Sunday the choir practices after the second service.',
  'The teacher asked us to read the next chapter at home.',
  'A new stall opened near the taxi park last week.',
  'The phone battery died before she could send the message.',
  'Neighbours gathered to watch the match on the small television.',
  'The mechanic said the car would be ready by evening.',
];

class VoiceEnrolmentScreen extends StatefulWidget {
  const VoiceEnrolmentScreen({super.key});

  @override
  State<VoiceEnrolmentScreen> createState() => _VoiceEnrolmentScreenState();
}

class _VoiceEnrolmentScreenState extends State<VoiceEnrolmentScreen> {
  final AudioRecorder _recorder = AudioRecorder();
  late final ApiClient _apiClient = ApiClient();
  late final TtsService _ttsService = ApiTtsService(apiClient: _apiClient);

  static const _recordConfig = RecordConfig(
    encoder: AudioEncoder.wav,
    sampleRate: 16000,
    numChannels: 1,
  );

  int _index = 0;
  final List<String> _recordedPaths = [];
  bool _submitting = false;
  String? _error;

  @override
  void initState() {
    super.initState();
    _startRecordingCurrentSentence();
  }

  Future<void> _startRecordingCurrentSentence() async {
    try {
      if (!await _recorder.hasPermission()) {
        setState(() => _error = 'Microphone permission was not granted.');
        return;
      }
      final micros = DateTime.now().microsecondsSinceEpoch;
      // On web there's no real filesystem to place a temp file on — `record`
      // ignores this path there and hands back a blob: URL from stop()
      // instead, so a bare filename is enough.
      final path = kIsWeb
          ? 'speech_companion_enroll_$micros.wav'
          : '${Directory.systemTemp.path}/speech_companion_enroll_$micros.wav';
      await _recorder.start(_recordConfig, path: path);
    } catch (error) {
      if (!mounted) return;
      setState(() => _error = 'Could not start recording: $error');
    }
  }

  Future<void> _next() async {
    final path = await _recorder.stop();
    if (path != null) _recordedPaths.add(path);

    if (_index == _sentences.length - 1) {
      await _finishEnrolment();
      return;
    }

    setState(() {
      _index += 1;
      _error = null;
    });
    await _startRecordingCurrentSentence();
  }

  Future<void> _finishEnrolment() async {
    setState(() => _submitting = true);
    try {
      final voiceId = await _ttsService.enrollVoice(_recordedPaths);
      VoiceSession.voiceId = voiceId;
    } catch (error) {
      // Enrolment can fail (e.g. the TTS model's host is unreachable or
      // out of quota) without blocking the rest of the app — the speaking
      // screen falls back to text-only when no voice_id is set.
      debugPrint('VoiceEnrolmentScreen: enrol failed — $error');
    }
    if (!mounted) return;
    context.go(Routes.ready);
  }

  @override
  void dispose() {
    _recorder.dispose();
    _apiClient.dispose();
    if (!kIsWeb) {
      for (final path in _recordedPaths) {
        File(path).delete().catchError((_) => File(path));
      }
    }
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final current = _index + 1;
    final remaining = _sentences.length - _index;
    final minutesLeft = (remaining * 15 / 60).ceil().clamp(1, 99);

    return Scaffold(
      body: SafeArea(
        child: Padding(
          padding: const EdgeInsets.fromLTRB(20, 20, 20, 20),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              const ScreenTitle('Setup · Step 2 of 3'),
              const SizedBox(height: 20),
              const Text(
                'Read this out, in your own time.',
                style: AppTextStyles.screenHeadline,
              ),
              const SizedBox(height: 10),
              const Text(
                'No rush, and stammering is fine. The app is learning how '
                'your voice sounds, not what you say.',
                style: AppTextStyles.body,
              ),
              const SizedBox(height: 24),
              Container(
                width: double.infinity,
                padding: const EdgeInsets.all(16),
                decoration: BoxDecoration(
                  color: AppColors.wash,
                  borderRadius: BorderRadius.circular(12),
                ),
                child: Text(
                  _sentences[_index],
                  style: AppTextStyles.transcript,
                ),
              ),
              const SizedBox(height: 20),
              Waveform(animate: !_submitting && _error == null),
              const SizedBox(height: 20),
              Row(
                mainAxisAlignment: MainAxisAlignment.spaceBetween,
                children: [
                  Text(
                    '$current of ${_sentences.length} sentences',
                    style: AppTextStyles.metaLabel,
                  ),
                  Text(
                    'about $minutesLeft min left',
                    style: AppTextStyles.metaLabel,
                  ),
                ],
              ),
              const SizedBox(height: 8),
              ClipRRect(
                borderRadius: BorderRadius.circular(2),
                child: LinearProgressIndicator(
                  value: current / _sentences.length,
                  minHeight: 4,
                  backgroundColor: AppColors.wash,
                  valueColor: const AlwaysStoppedAnimation(AppColors.ink),
                ),
              ),
              if (_error != null) ...[
                const SizedBox(height: 12),
                Text(
                  _error!,
                  style: AppTextStyles.body.copyWith(color: AppColors.stuck),
                ),
              ],
              const Spacer(),
              AppButton(
                label: _submitting
                    ? 'Setting up your voice...'
                    : _index == _sentences.length - 1
                    ? 'Finish'
                    : 'Next sentence',
                onPressed: _submitting ? null : _next,
              ),
            ],
          ),
        ),
      ),
    );
  }
}
