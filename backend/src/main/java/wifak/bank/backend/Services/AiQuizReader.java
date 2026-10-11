package wifak.bank.backend.Services;

import com.fasterxml.jackson.core.type.TypeReference;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import org.springframework.stereotype.Component;
import wifak.bank.backend.Repositories.CourseAiAnalysisRepository;

import java.util.ArrayList;
import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * Lecture du quiz généré par l'IA pour un cours (stocké dans l'analyse IA)
 * et des réponses des apprenants (JSON {"index": "option choisie"}).
 */
@Component
public class AiQuizReader {

    /** Une question du quiz IA. */
    public record AiQuizQuestion(int index, String question, List<String> options,
                                 String correctAnswer, String difficulty) {}

    private final CourseAiAnalysisRepository analysisRepository;
    private final ObjectMapper objectMapper;

    public AiQuizReader(CourseAiAnalysisRepository analysisRepository, ObjectMapper objectMapper) {
        this.analysisRepository = analysisRepository;
        this.objectMapper = objectMapper;
    }

    public List<AiQuizQuestion> questions(Long courseId) {
        return analysisRepository.findByCourseId(courseId).map(analysis -> {
            try {
                JsonNode quiz = objectMapper.readTree(analysis.getAnalysisJson()).path("quiz");
                List<AiQuizQuestion> result = new ArrayList<>();
                int index = 0;
                for (JsonNode q : quiz) {
                    List<String> options = new ArrayList<>();
                    q.path("options").forEach(o -> options.add(o.asText()));
                    result.add(new AiQuizQuestion(index++, q.path("question").asText(""), options,
                            q.path("correct_answer").asText(""), q.path("difficulty").asText("")));
                }
                return result;
            } catch (Exception ex) {
                return Collections.<AiQuizQuestion>emptyList();
            }
        }).orElse(Collections.emptyList());
    }

    public Map<String, String> readAnswers(String json) {
        if (json == null || json.isBlank()) {
            return new LinkedHashMap<>();
        }
        try {
            return objectMapper.readValue(json, new TypeReference<LinkedHashMap<String, String>>() {});
        } catch (Exception ex) {
            return new LinkedHashMap<>();
        }
    }

    public String writeAnswers(Map<String, String> answers) {
        try {
            return objectMapper.writeValueAsString(answers);
        } catch (Exception ex) {
            return "{}";
        }
    }
}
