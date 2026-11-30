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
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/**
 * Lecture du quiz généré par l'IA pour un cours (stocké dans l'analyse IA)
 * et des réponses des apprenants (JSON {"index": "option choisie"}).
 */
@Component
public class AiQuizReader {

    /**
     * Une question du quiz IA. {@code concept} = notion évaluée (partie du cours) et {@code page} = page
     * source ; null quand l'analyse ne les contient pas.
     */
    public record AiQuizQuestion(int index, String question, List<String> options,
                                 String correctAnswer, String difficulty,
                                 String concept, Integer page, String explanation) {}

    // Explication des questions générées : « D'après le cours (p. 12, « Partie ») : … »
    private static final Pattern EXPLANATION_SOURCE =
            Pattern.compile("\\(p\\.\\s*(\\d+)\\s*,\\s*[«“\"]\\s*(.*?)\\s*[»”\"]\\s*\\)");
    private static final Pattern LEADING_NUMBER = Pattern.compile("^(?:[❖•▪►➢*\\-–]+\\s*)?(?:(?:\\d+(?:\\.\\d+)*[.)]?|[IVX]+[.)])\\s+)?");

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
                    String explanation = q.path("explanation").asText("");
                    Matcher source = EXPLANATION_SOURCE.matcher(explanation);
                    boolean hasSource = source.find();
                    String concept = clean(q.path("concept").asText(""));
                    if (concept == null && hasSource) {
                        concept = clean(source.group(2));   // anciennes analyses : partie citée dans l'explication
                    }
                    Integer page = q.path("page").canConvertToInt() ? Integer.valueOf(q.path("page").asInt())
                            : (hasSource ? Integer.valueOf(source.group(1)) : null);
                    result.add(new AiQuizQuestion(index++, q.path("question").asText(""), options,
                            q.path("correct_answer").asText(""), q.path("difficulty").asText(""),
                            concept, page, explanation));
                }
                return result;
            } catch (Exception ex) {
                return Collections.<AiQuizQuestion>emptyList();
            }
        }).orElse(Collections.emptyList());
    }

    /** Titre de partie sans numérotation ni puce ; null s'il est vide. */
    private static String clean(String title) {
        if (title == null) {
            return null;
        }
        String t = LEADING_NUMBER.matcher(title.replaceAll("\\s+", " ").trim()).replaceFirst("").trim();
        t = t.replaceAll("^[\\s:–-]+|[\\s:–-]+$", "");
        return t.isEmpty() ? null : t;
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
