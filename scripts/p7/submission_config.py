"""Single source of truth for personal/cover fields in P7 deliverables.

Fill the unknown fields here, then rerun the report and defense build scripts.
The course PDF does not specify a course name, so an unknown value must remain
an explicit placeholder rather than a guess.
"""

COURSE_NAME = "计算机组成与体系结构"
STUDENT_NAME = "安玲玉 熊可昕"
STUDENT_ID = "2024141530124 2024141530097"
COMPLETION_DATE = "2026年12月"

ZIP_STEM = "Qwen3_Course_Project_Final_Archive"


def report_value(value: str) -> str:
    """Format a field for the Markdown/HTML report cover."""
    return value if value != "【待填写】" else "____________________（待填写）"


def is_pending(value: str) -> bool:
    return value == "【待填写】"
