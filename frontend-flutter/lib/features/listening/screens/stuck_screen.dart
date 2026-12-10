import 'package:flutter/material.dart';
import 'package:go_router/go_router.dart';

import '../../../core/router/route_names.dart';
import '../../../core/theme/app_colors.dart';
import '../../../core/theme/app_text_styles.dart';
import '../../../core/widgets/app_button.dart';
import '../../../core/widgets/screen_title.dart';
import '../../../core/widgets/waveform.dart';
import '../../../models/guess.dart';
import '../../../models/speaking_screen_args.dart';
import '../../../models/stuck_screen_args.dart';

class StuckScreen extends StatelessWidget {
  const StuckScreen({super.key, this.args});

  final StuckScreenArgs? args;

  void _speak(BuildContext context, String text) {
    context.go(Routes.speaking, extra: SpeakingScreenArgs(text: text));
  }

  @override
  Widget build(BuildContext context) {
    final transcript = args?.transcript ?? '';
    final guesses = args?.guesses ?? const <Guess>[];

    return Scaffold(
      body: SafeArea(
        child: Padding(
          padding: const EdgeInsets.fromLTRB(20, 20, 20, 20),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              const ScreenTitle('Speech support'),
              const SizedBox(height: 20),
              const Text(
                'It sounds like you’re stuck',
                style: AppTextStyles.screenHeadline,
              ),
              const SizedBox(height: 10),
              const Text(
                'That’s okay. Take a breath — here’s what you might be '
                'trying to say.',
                style: AppTextStyles.body,
              ),
              const SizedBox(height: 20),
              if (transcript.isNotEmpty) ...[
                Container(
                  width: double.infinity,
                  padding: const EdgeInsets.all(16),
                  decoration: BoxDecoration(
                    color: AppColors.stuckWash,
                    borderRadius: BorderRadius.circular(12),
                  ),
                  child: Text(transcript, style: AppTextStyles.transcript),
                ),
                const SizedBox(height: 16),
              ],
              const Waveform(mode: WaveformMode.stuck),
              const SizedBox(height: 20),
              if (guesses.isNotEmpty) ...[
                const Text('Tap the word you meant', style: AppTextStyles.body),
                const SizedBox(height: 12),
                for (final guess in guesses) ...[
                  _GuessRow(
                    guess: guess,
                    onTap: () => _speak(context, '$transcript ${guess.text}'),
                  ),
                  const SizedBox(height: 8),
                ],
              ] else
                AppButton(
                  label: 'Say it in my voice',
                  onPressed: () => _speak(
                    context,
                    transcript.isEmpty ? 'I need a moment, please.' : transcript,
                  ),
                ),
              const SizedBox(height: 12),
              AppButton(
                label: "No, I've got it",
                variant: AppButtonVariant.ghost,
                onPressed: () => context.go(Routes.listening),
              ),
              const Spacer(),
              Row(
                mainAxisAlignment: MainAxisAlignment.center,
                children: [
                  const Icon(
                    Icons.check_circle_outline_rounded,
                    size: 18,
                    color: AppColors.spoken,
                  ),
                  const SizedBox(width: 8),
                  Text(
                    'Take your time. You’re in control.',
                    style: AppTextStyles.body,
                  ),
                ],
              ),
              const SizedBox(height: 10),
            ],
          ),
        ),
      ),
    );
  }
}

class _GuessRow extends StatelessWidget {
  const _GuessRow({required this.guess, required this.onTap});

  final Guess guess;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final confidencePercent = (guess.confidence * 100).round();
    return Material(
      color: AppColors.paper,
      borderRadius: BorderRadius.circular(12),
      child: InkWell(
        borderRadius: BorderRadius.circular(12),
        onTap: onTap,
        child: Container(
          width: double.infinity,
          padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 14),
          decoration: BoxDecoration(
            borderRadius: BorderRadius.circular(12),
            border: Border.all(color: AppColors.line),
          ),
          child: Row(
            children: [
              Expanded(
                child: Text(guess.text, style: AppTextStyles.candidateWord),
              ),
              Text('$confidencePercent%', style: AppTextStyles.metaLabel),
            ],
          ),
        ),
      ),
    );
  }
}
