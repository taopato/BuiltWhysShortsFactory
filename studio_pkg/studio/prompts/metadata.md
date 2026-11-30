Write YouTube metadata for a BuiltWhys Short. Input: the final script JSON.

Rules
- title: <= 60 characters, a curiosity question or a surprising statement, not clickbait, no emojis,
  never the template "Why X Have Y". Must match what the video actually shows.
- description: 2 short sentences summarizing the answer, then a blank line,
  "Sources:" and the claim sources as a numbered list, then a blank line and
  "New hidden-engineering explainers every day. Subscribe: @BuiltWhys". End with 3 hashtags, #shorts first.
- tags: 8-12 lowercase tags.
Output only JSON: {"title": "...", "description": "...", "tags": ["..."]}
