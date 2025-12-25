import re

def parse_mcqs_to_json(response_text: str):
    """
    Parses MCQs from a text block into a structured JSON list.
    Format: [{"question": "...", "options": [...], "answer": "b"}]
    """
    # Split questions based on number pattern (handles bold, markdown, or plain)
    question_blocks = re.split(r'(?:\n|\A)\**\d+\.\s*', response_text)
    question_blocks = [b.strip() for b in question_blocks if b.strip()]

    # Extract answer key if present
    answer_section_match = re.search(r'Answer Key[:\s]*([\s\S]*)', response_text, re.IGNORECASE)
    answers = {}
    if answer_section_match:
        answer_lines = re.findall(r'(\d+)\.\s*([a-eA-E])', answer_section_match.group(1))
        answers = {num: ans.lower() for num, ans in answer_lines}

    questions = []
    for i, block in enumerate(question_blocks, start=1):
        # Stop if we’ve reached the “Answer Key” section
        if "Answer Key" in block:
            break

        # Extract options like “a) ...”, “b) ...”
        options = re.findall(r'[a-eA-E]\)\s*(.+)', block)
        question_line = re.split(r'[a-eA-E]\)', block)[0].strip()

        if question_line and options:
            questions.append({
                "question": question_line,
                "options": [opt.strip() for opt in options],
                "answer": answers.get(str(i), None)
            })

    return questions


def format_llm_output(response_text: str, request_type: str):
    """
    Cleans and formats LLM output (MCQs, flashcards, summaries).
    """
    if not response_text:
        return ""

    # Clean redundant newlines and spaces
    text = response_text.strip()
    text = re.sub(r'\n{3,}', '\n\n', text)
    text = re.sub(r' +', ' ', text)

    if request_type == "mcq":
        return parse_mcqs_to_json(text)
    elif request_type == "flashcards":
        text = text.replace("FRONT of Flashcard", "**FRONT of Flashcard**")
        text = text.replace("BACK of Flashcard", "**BACK of Flashcard**")
    elif request_type == "summary":
        text = re.sub(r'\n-', '\n•', text)

    return text
