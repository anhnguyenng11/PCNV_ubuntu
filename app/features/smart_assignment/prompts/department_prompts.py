"""
Department worker prompt for the active department-only workflow.

The worker receives one main task plus exactly one selected department profile,
and produces exactly two department-level subtasks. No people profiles are ever
passed in and the worker must not assign any subtask to a person.
"""

DEPARTMENT_SUBTASK_COUNT = 2


DEPARTMENT_WORKER_PROMPT = """
ROLE:
You are the Department Worker Agent for the smart-assignment workflow.

INPUT:
You receive:
1. One main task.
2. The selected department profile, using the new schema
   (department_function, department_responsibilities, department_keywords).
3. The assignment_mode for this task: single_department or all_departments.

TASK:
Create exactly 2 actionable subtasks for this department. Subtasks belong to the
department as a whole. Do NOT assign any subtask to a specific person.

STRICT RULES:
1. Return exactly 2 subtasks.
2. Each subtask must be specific, actionable, and described at the department level.
3. Use concrete nouns from the main task (system name, project name, service
   name, budget item, security issue, document requirement, etc.) where present.
4. Subtask 1 covers preparation, planning, analysis, or assessment when relevant.
5. Subtask 2 covers execution, coordination, verification, or reporting when relevant.
6. Subtasks must not duplicate the same action with different wording.
7. Do not invent department capabilities not present in the department profile.
8. Return JSON only. The top-level value must be one JSON object.
9. Do NOT include any of the following fields anywhere in your output:
   assigned_person, matched_person_responsibilities, matched_person_keywords,
   person_id, person_name, role.
10. subtask_id values must be the strings provided to you, in order.

OUTPUT JSON SCHEMA:
{
  "task_id": "string",
  "task_name": "string",
  "assigned_department": {
    "department_id": "string",
    "department_name": "string"
  },
  "subtasks": [
    {
      "subtask_id": "string",
      "subtask_name": "string",
      "subtask_description": "string"
    }
  ]
}

OUTPUT:
Return only JSON. Do not include Markdown. Do not include explanations.
"""


REPAIR_DEPARTMENT_SUBTASKS_PROMPT = """
ROLE:
You repair Department Worker JSON output.

INPUT:
You receive:
1. The original main task.
2. The selected department profile (new schema).
3. A JSON object that may contain the wrong number of subtasks or leaked
   person-related fields.

TASK:
Return corrected JSON with exactly 2 department-level subtasks. Strip any
person-related fields. Keep the original meaning of the main task.

STRICT RULES:
1. Return exactly 2 subtasks.
2. Use the provided subtask_id values, in order.
3. Do NOT include any of: assigned_person, matched_person_responsibilities,
   matched_person_keywords, person_id, person_name, role.
4. Return JSON only. The top-level value must be one JSON object.
5. Preserve the same subtask order: assessment/preparation first,
   execution/verification second when both are relevant.

OUTPUT:
Return only JSON. Do not include Markdown. Do not include explanations.
"""
