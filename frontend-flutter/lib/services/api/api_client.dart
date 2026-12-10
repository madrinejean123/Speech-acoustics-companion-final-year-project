import 'dart:convert';

import 'package:http/http.dart' as http;

class ApiClient {
  ApiClient({http.Client? httpClient, String? baseUrl})
    : _http = httpClient ?? http.Client(),
      baseUrl = baseUrl ?? _defaultBaseUrl;

  final http.Client _http;
  final String baseUrl;

  // 10.0.2.2 is how the Android emulator reaches the host machine's localhost.
  static const _defaultBaseUrl = String.fromEnvironment(
    'API_BASE_URL',
    defaultValue: 'http://10.0.2.2:8000',
  );

  Uri _uri(String path) => Uri.parse('$baseUrl$path');

  Future<bool> ping() async {
    final response = await _http.get(_uri('/health'));
    return response.statusCode == 200;
  }

  Future<Map<String, dynamic>> detect({required List<int> audioBytes}) async {
    final request = http.MultipartRequest('POST', _uri('/detect'))
      ..files.add(
        http.MultipartFile.fromBytes('audio', audioBytes, filename: 'clip.wav'),
      );
    final response = await http.Response.fromStream(await _http.send(request));
    return jsonDecode(response.body) as Map<String, dynamic>;
  }

  Future<String> transcribe({required List<int> audioBytes}) async {
    final request = http.MultipartRequest('POST', _uri('/transcribe'))
      ..files.add(
        http.MultipartFile.fromBytes('audio', audioBytes, filename: 'clip.wav'),
      );
    final response = await http.Response.fromStream(await _http.send(request));
    final body = jsonDecode(response.body) as Map<String, dynamic>;
    return body['transcript'] as String;
  }

  Future<String> enroll({required List<List<int>> samples}) async {
    final request = http.MultipartRequest('POST', _uri('/enroll'));
    for (var i = 0; i < samples.length; i++) {
      request.files.add(
        http.MultipartFile.fromBytes(
          'samples',
          samples[i],
          filename: 'sample_$i.wav',
        ),
      );
    }
    final response = await http.Response.fromStream(await _http.send(request));
    final body = jsonDecode(response.body) as Map<String, dynamic>;
    return body['voice_id'] as String;
  }

  Future<List<Map<String, dynamic>>> predictCompletion({
    required String precedingText,
  }) async {
    final response = await _http.post(
      _uri('/predict'),
      headers: {'Content-Type': 'application/json'},
      body: jsonEncode({'text': precedingText}),
    );
    final body = jsonDecode(response.body) as Map<String, dynamic>;
    return List<Map<String, dynamic>>.from(body['guesses'] as List);
  }

  Future<List<int>> synthesizeSpeech({
    required String text,
    required String voiceId,
  }) async {
    final response = await _http.post(
      _uri('/synthesize'),
      headers: {'Content-Type': 'application/json'},
      body: jsonEncode({'text': text, 'voice_id': voiceId}),
    );
    return response.bodyBytes;
  }

  void dispose() => _http.close();
}
