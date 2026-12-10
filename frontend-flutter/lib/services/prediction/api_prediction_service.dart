import '../../models/guess.dart';
import '../api/api_client.dart';
import 'prediction_service.dart';

class ApiPredictionService implements PredictionService {
  ApiPredictionService({required this._apiClient});

  final ApiClient _apiClient;

  @override
  Future<List<Guess>> predict({required String precedingText}) async {
    // A trailing space marks the word-boundary the backend's predictor
    // learned to condition on during training — see
    // backend-fastapi/app/schemas/predict.py.
    final text = precedingText.endsWith(' ')
        ? precedingText
        : '$precedingText ';
    final guesses = await _apiClient.predictCompletion(precedingText: text);
    return guesses
        .map(
          (g) => Guess(
            text: g['text'] as String,
            confidence: (g['confidence'] as num).toDouble(),
          ),
        )
        .toList();
  }
}
