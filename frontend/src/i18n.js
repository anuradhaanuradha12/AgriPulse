// Interface labels for the regional languages supported by AgriPulse.
// The AI agronomist output itself is generated natively in the chosen language by Gemini.
export const LANGUAGES = [
  { code: "en", name: "English", native: "English", speech: "en-IN" },
  { code: "kn", name: "Kannada", native: "ಕನ್ನಡ", speech: "kn-IN" },
  { code: "te", name: "Telugu", native: "తెలుగు", speech: "te-IN" },
  { code: "hi", name: "Hindi", native: "हिन्दी", speech: "hi-IN" },
  { code: "mr", name: "Marathi", native: "मराठी", speech: "mr-IN" },
  { code: "ta", name: "Tamil", native: "தமிழ்", speech: "ta-IN" },
  { code: "pa", name: "Punjabi", native: "ਪੰਜਾਬੀ", speech: "pa-IN" },
  { code: "es", name: "Spanish", native: "Español", speech: "es-ES" },
];

const T = {
  dashboard:   { en: "My field", kn: "ನನ್ನ ಹೊಲ", te: "నా పొలం", hi: "मेरा खेत", mr: "माझे शेत", ta: "என் வயல்", pa: "ਮੇਰਾ ਖੇਤ", es: "Mi campo" },
  soil:        { en: "Soil profile", kn: "ಮಣ್ಣಿನ ವಿವರ", te: "నేల వివరాలు", hi: "मिट्टी प्रोफ़ाइल", mr: "माती प्रोफाइल", ta: "மண் விவரம்", pa: "ਮਿੱਟੀ ਪ੍ਰੋਫਾਈਲ", es: "Perfil del suelo" },
  agronomist:  { en: "AI agronomist", kn: "AI ಕೃಷಿ ತಜ್ಞ", te: "AI వ్యవసాయ నిపుణుడు", hi: "AI कृषि विशेषज्ञ", mr: "AI कृषी तज्ञ", ta: "AI வேளாண் நிபுணர்", pa: "AI ਖੇਤੀ ਮਾਹਿਰ", es: "Agrónomo IA" },
  alerts:      { en: "Alerts", kn: "ಎಚ್ಚರಿಕೆಗಳು", te: "హెచ్చరికలు", hi: "चेतावनियाँ", mr: "सूचना", ta: "எச்சரிக்கைகள்", pa: "ਚੇਤਾਵਨੀਆਂ", es: "Alertas" },
  signOut:     { en: "Sign out", kn: "ಹೊರಗೆ", te: "నిష్క్రమించు", hi: "साइन आउट", mr: "बाहेर पडा", ta: "வெளியேறு", pa: "ਸਾਈਨ ਆਉਟ", es: "Cerrar sesión" },
  soil_moisture: { en: "Soil moisture", kn: "ಮಣ್ಣಿನ ತೇವಾಂಶ", te: "నేల తేమ", hi: "मिट्टी की नमी", mr: "मातीतील ओलावा", ta: "மண் ஈரப்பதம்", pa: "ਮਿੱਟੀ ਦੀ ਨਮੀ", es: "Humedad del suelo" },
  soil_temp:   { en: "Soil temperature", kn: "ಮಣ್ಣಿನ ತಾಪಮಾನ", te: "నేల ఉష్ణోగ్రత", hi: "मिट्टी का तापमान", mr: "मातीचे तापमान", ta: "மண் வெப்பநிலை", pa: "ਮਿੱਟੀ ਦਾ ਤਾਪਮਾਨ", es: "Temperatura del suelo" },
  soil_ph:     { en: "Soil pH", kn: "ಮಣ್ಣಿನ pH", te: "నేల pH", hi: "मिट्टी pH", mr: "माती pH", ta: "மண் pH", pa: "ਮਿੱਟੀ pH", es: "pH del suelo" },
  air_temp:    { en: "Air temperature", kn: "ಗಾಳಿಯ ತಾಪಮಾನ", te: "గాలి ఉష్ణోగ్రత", hi: "हवा का तापमान", mr: "हवेचे तापमान", ta: "காற்று வெப்பநிலை", pa: "ਹਵਾ ਦਾ ਤਾਪਮਾਨ", es: "Temperatura del aire" },
  air_humidity:{ en: "Air humidity", kn: "ಗಾಳಿಯ ಆರ್ದ್ರತೆ", te: "గాలి తేమ", hi: "हवा की नमी", mr: "हवेतील आर्द्रता", ta: "காற்று ஈரப்பதம்", pa: "ਹਵਾ ਦੀ ਨਮੀ", es: "Humedad del aire" },
  water_tank_level: { en: "Water tank", kn: "ನೀರಿನ ಟ್ಯಾಂಕ್", te: "నీటి ట్యాంక్", hi: "पानी की टंकी", mr: "पाण्याची टाकी", ta: "நீர் தொட்டி", pa: "ਪਾਣੀ ਦੀ ਟੈਂਕੀ", es: "Tanque de agua" },
  valve:       { en: "Water valve", kn: "ನೀರಿನ ಕವಾಟ", te: "నీటి వాల్వ్", hi: "पानी का वाल्व", mr: "पाण्याचा झडप", ta: "நீர் வால்வு", pa: "ਪਾਣੀ ਵਾਲਵ", es: "Válvula de agua" },
  startWater:  { en: "Start watering", kn: "ನೀರು ಹಾಯಿಸಿ", te: "నీరు పెట్టు", hi: "सिंचाई शुरू करें", mr: "पाणी सुरू करा", ta: "நீர் பாய்ச்சு", pa: "ਪਾਣੀ ਸ਼ੁਰੂ ਕਰੋ", es: "Empezar riego" },
  stopWater:   { en: "Stop watering", kn: "ನೀರು ನಿಲ್ಲಿಸಿ", te: "నీరు ఆపు", hi: "सिंचाई रोकें", mr: "पाणी बंद करा", ta: "நீர் நிறுத்து", pa: "ਪਾਣੀ ਬੰਦ ਕਰੋ", es: "Detener riego" },
  bestCrop:    { en: "Best crop for these conditions", kn: "ಈ ಸ್ಥಿತಿಗೆ ಉತ್ತಮ ಬೆಳೆ", te: "ఈ పరిస్థితులకు ఉత్తమ పంట", hi: "इन परिस्थितियों के लिए सबसे अच्छी फसल", mr: "या परिस्थितीसाठी सर्वोत्तम पीक", ta: "இந்த நிலைக்கு சிறந்த பயிர்", pa: "ਇਨ੍ਹਾਂ ਹਾਲਾਤਾਂ ਲਈ ਵਧੀਆ ਫ਼ਸਲ", es: "Mejor cultivo para estas condiciones" },
  irrigationPlan: { en: "Irrigation plan", kn: "ನೀರಾವರಿ ಯೋಜನೆ", te: "నీటిపారుదల ప్రణాళిక", hi: "सिंचाई योजना", mr: "सिंचन योजना", ta: "நீர்ப்பாசன திட்டம்", pa: "ਸਿੰਚਾਈ ਯੋਜਨਾ", es: "Plan de riego" },
  generateReport: { en: "Get full report", kn: "ಪೂರ್ಣ ವರದಿ ಪಡೆಯಿರಿ", te: "పూర్తి నివేదిక పొందండి", hi: "पूरी रिपोर्ट पाएं", mr: "संपूर्ण अहवाल मिळवा", ta: "முழு அறிக்கை பெறுக", pa: "ਪੂਰੀ ਰਿਪੋਰਟ ਲਓ", es: "Obtener informe completo" },
  ask:         { en: "Ask", kn: "ಕೇಳಿ", te: "అడగండి", hi: "पूछें", mr: "विचारा", ta: "கேள்", pa: "ਪੁੱਛੋ", es: "Preguntar" },
  speak:       { en: "Speak your question", kn: "ನಿಮ್ಮ ಪ್ರಶ್ನೆ ಹೇಳಿ", te: "మీ ప్రశ్న చెప్పండి", hi: "अपना प्रश्न बोलें", mr: "तुमचा प्रश्न बोला", ta: "உங்கள் கேள்வியைச் சொல்லுங்கள்", pa: "ਆਪਣਾ ਸਵਾਲ ਬੋਲੋ", es: "Diga su pregunta" },
  listen:      { en: "Read aloud", kn: "ಓದಿ ಹೇಳು", te: "చదివి వినిపించు", hi: "सुनाएँ", mr: "वाचून दाखवा", ta: "உரக்கப் படி", pa: "ਪੜ੍ਹ ਕੇ ਸੁਣਾਓ", es: "Leer en voz alta" },
  detectLocation: { en: "Auto-detect farm location", kn: "ಹೊಲದ ಸ್ಥಳ ಪತ್ತೆ ಮಾಡಿ", te: "పొలం స్థానం గుర్తించు", hi: "खेत का स्थान पता करें", mr: "शेताचे स्थान शोधा", ta: "வயல் இடத்தைக் கண்டறி", pa: "ਖੇਤ ਦੀ ਥਾਂ ਲੱਭੋ", es: "Detectar ubicación" },
  weather:     { en: "Weather", kn: "ಹವಾಮಾನ", te: "వాతావరణం", hi: "मौसम", mr: "हवामान", ta: "வானிலை", pa: "ਮੌਸਮ", es: "Clima" },
  crops:       { en: "Crops & fertilizer", kn: "ಬೆಳೆ ಮತ್ತು ಗೊಬ್ಬರ", te: "పంటలు & ఎరువు", hi: "फसल और उर्वरक", mr: "पीक व खते", ta: "பயிர்கள் & உரம்", pa: "ਫ਼ਸਲਾਂ ਅਤੇ ਖਾਦ", es: "Cultivos y fertilizante" },
  irrigation:  { en: "Smart irrigation", kn: "ಸ್ಮಾರ್ಟ್ ನೀರಾವರಿ", te: "స్మార్ట్ నీటిపారుదల", hi: "स्मार्ट सिंचाई", mr: "स्मार्ट सिंचन", ta: "ஸ்மார்ட் நீர்ப்பாசனம்", pa: "ਸਮਾਰਟ ਸਿੰਚਾਈ", es: "Riego inteligente" },
  cropHealth:  { en: "Crop health", kn: "ಬೆಳೆ ಆರೋಗ್ಯ", te: "పంట ఆరోగ్యం", hi: "फसल स्वास्थ्य", mr: "पीक आरोग्य", ta: "பயிர் நலம்", pa: "ਫ਼ਸਲ ਸਿਹਤ", es: "Salud del cultivo" },
  growth:      { en: "Growth & yield", kn: "ಬೆಳವಣಿಗೆ ಮತ್ತು ಇಳುವರಿ", te: "పెరుగుదల & దిగుబడి", hi: "वृद्धि और उपज", mr: "वाढ व उत्पादन", ta: "வளர்ச்சி & விளைச்சல்", pa: "ਵਾਧਾ ਅਤੇ ਝਾੜ", es: "Crecimiento y rendimiento" },
  activities:  { en: "Activities", kn: "ಚಟುವಟಿಕೆಗಳು", te: "కార్యకలాపాలు", hi: "गतिविधियाँ", mr: "उपक्रम", ta: "நடவடிக்கைகள்", pa: "ਗਤੀਵਿਧੀਆਂ", es: "Actividades" },
  reports:     { en: "Farm report", kn: "ಜಮೀನಿನ ವರದಿ", te: "పొలం నివేదిక", hi: "फार्म रिपोर्ट", mr: "शेत अहवाल", ta: "பண்ணை அறிக்கை", pa: "ਫਾਰਮ ਰਿਪੋਰਟ", es: "Informe agrícola" },
};

export function translate(key, lang) {
  return T[key]?.[lang] || T[key]?.en || key;
}

export function speechCode(lang) {
  return LANGUAGES.find((l) => l.code === lang)?.speech || "en-IN";
}
