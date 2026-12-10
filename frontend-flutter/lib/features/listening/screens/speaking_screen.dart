import 'package:flutter/material.dart';
import 'package:go_router/go_router.dart';

import '../../../core/router/route_names.dart';
import '../../../core/theme/app_colors.dart';
import '../../../core/theme/app_text_styles.dart';
import '../../../core/widgets/app_button.dart';
import '../../../core/widgets/screen_title.dart';
import '../../../core/widgets/waveform.dart';
import '../../../models/speaking_screen_args.dart';
import '../../../services/api/api_client.dart';
import '../../../services/session/voice_session.dart';
import '../../../services/tts/api_tts_service.dart';
import '../../../services/tts/tts_service.dart';

class SpeakingScreen extends StatefulWidget {
  const SpeakingScreen({super.key, this.args});

  final SpeakingScreenArgs? args;

  @override
  State<SpeakingScreen> createState() => _SpeakingScreenState();
}

class _SpeakingScreenState extends State<SpeakingScreen> {
  late final ApiClient _apiClient = ApiClient();
  late final TtsService _ttsService = ApiTtsService(apiClient: _apiClient);

  bool _speaking = false;
  String? _error;

  @override
  void initState() {
    super.initState();
    _speak();
  }

  Future<void> _speak() async {
    final text = widget.args?.text;
    final voiceId = VoiceSession.voiceId;
    if (text == null || text.isEmpty) return;
    if (voiceId == null) {
      setState(() => _error = 'No enrolled voice yet — showing text only.');
      return;
    }
    setState(() {
      _speaking = true;
      _error = null;
    });
    try {
      await _ttsService.speak(text: text, voiceId: voiceId);
    } catch (error) {
      if (!mounted) return;
      setState(() => _error = 'Could not speak: $error');
    } finally {
      if (mounted) setState(() => _speaking = false);
    }
  }

  Future<void> _stop() async {
    await _ttsService.stop();
    if (!mounted) return;
    context.go(Routes.listening);
  }

  @override
  void dispose() {
    _apiClient.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final text = widget.args?.text ?? 'Let me say it for you';

    return Scaffold(
      body: SafeArea(
        child: Padding(
          padding: const EdgeInsets.fromLTRB(20, 20, 20, 20),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              const ScreenTitle('Speaking for you'),
              const SizedBox(height: 20),
              Text(
                _speaking ? 'Speaking...' : 'Here’s your message',
                style: AppTextStyles.screenHeadline,
              ),
              const SizedBox(height: 16),
              Container(
                width: double.infinity,
                padding: const EdgeInsets.all(16),
                decoration: BoxDecoration(
                  color: AppColors.spokenWash,
                  borderRadius: BorderRadius.circular(12),
                ),
                child: Text(text, style: AppTextStyles.transcript),
              ),
              const SizedBox(height: 20),
              Waveform(mode: WaveformMode.spoken, animate: _speaking),
              if (_error != null) ...[
                const SizedBox(height: 12),
                Text(
                  _error!,
                  style: AppTextStyles.body.copyWith(color: AppColors.stuck),
                ),
              ],
              const Spacer(),
              AppButton(label: 'Stop speaking', onPressed: _stop),
              const SizedBox(height: 12),
              AppButton(
                label: 'Return to listening',
                variant: AppButtonVariant.ghost,
                onPressed: () => context.go(Routes.listening),
              ),
              const SizedBox(height: 10),
            ],
          ),
        ),
      ),
    );
  }
}
