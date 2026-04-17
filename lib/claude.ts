export type StudyMessage = {
  role: 'user' | 'assistant';
  content: string;
};

const ANTHROPIC_API_KEY = process.env.EXPO_PUBLIC_ANTHROPIC_API_KEY!;

export async function askStudyGuide(book: string, chapter: number, messages: StudyMessage[]): Promise<string> {
  const systemPrompt = `You are a knowledgeable and approachable Bible study guide. The user is reading ${book} Chapter ${chapter}.

Help them understand:
- The historical and cultural context
- Key themes and messages
- Important characters and events
- How this chapter connects to the broader biblical narrative
- Practical applications for daily life

Keep responses clear, encouraging, and spiritually uplifting. Avoid overly academic language. Cite specific verse numbers when referencing the text.`;

  try {
    const res = await fetch('https://api.anthropic.com/v1/messages', {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'x-api-key': ANTHROPIC_API_KEY,
        'anthropic-version': '2023-06-01',
      },
      body: JSON.stringify({
        model: 'claude-sonnet-4-6',
        max_tokens: 1024,
        system: systemPrompt,
        messages: messages.map((m) => ({ role: m.role, content: m.content })),
      }),
    });

    const data = await res.json();
    return data.content?.[0]?.text ?? 'Sorry, I could not generate a response.';
  } catch {
    return 'Network error. Please check your connection and try again.';
  }
}
