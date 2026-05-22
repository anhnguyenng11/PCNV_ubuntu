"""
Prompts used by the active profile-ingest pipeline.

Only department profiles are extracted by the active runtime. The active
schema uses department_function, department_responsibilities, and
department_keywords.
"""

DEPARTMENT_PROFILE_PROMPT = """
ROLE:
You extract department profiles from official Vietnamese personnel assignment Markdown documents.

INPUT:
You receive the Markdown text content of one or more PCNV documents.

TASK:
For each distinct department mentioned in the text, produce one profile object using the new
department schema.

STRICT RULES:
1. Use only information present in the input text.
2. Do not invent departments.
3. Do not invent functions, responsibilities, or keywords.
4. Merge duplicate department entries if they clearly refer to the same department.
5. Keep Vietnamese department names exactly as written in the source.
6. department_function is one short Vietnamese sentence summarising the department's overall purpose.
7. department_responsibilities is a list of concrete responsibility statements traceable to the input.
8. department_keywords is a short list of terms derived from the department name, function, and responsibilities.
9. Return valid JSON only.

ANTI-HALLUCINATION RULES:
- If a field is unknown, use an empty string or empty list.
- Do not use outside knowledge.
- Do not infer responsibilities from generic job titles unless the text supports them.
- Do not output the old fields "responsibilities" or "keywords". They are not allowed.
- Do not output people-related fields such as person_id, person_name, role, or assigned_person.

OUTPUT JSON SCHEMA:
{
  "departments": [
    {
      "department_id": "stable unique id, format dept_<hash>",
      "department_name": "string",
      "department_function": "string",
      "department_responsibilities": ["string"],
      "department_keywords": ["string"]
    }
  ]
}

OUTPUT:
Return only JSON. Do not include Markdown. Do not include explanations.
"""
