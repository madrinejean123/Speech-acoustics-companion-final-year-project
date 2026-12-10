import 'guess.dart';

/// Passed as `extra` when navigating to the stuck screen.
class StuckScreenArgs {
  const StuckScreenArgs({required this.transcript, required this.guesses});

  final String transcript;
  final List<Guess> guesses;
}
