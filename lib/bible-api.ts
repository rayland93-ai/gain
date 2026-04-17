const API_KEY = process.env.EXPO_PUBLIC_BIBLE_API_KEY!;
const BASE_URL = 'https://api.scripture.api.bible/v1';

export type BibleVerse = {
  number: number;
  text: string;
};

const BOOK_ID_MAP: Record<string, string> = {
  Genesis: 'GEN', Exodus: 'EXO', Leviticus: 'LEV', Numbers: 'NUM', Deuteronomy: 'DEU',
  Joshua: 'JOS', Judges: 'JDG', Ruth: 'RUT', '1 Samuel': '1SA', '2 Samuel': '2SA',
  '1 Kings': '1KI', '2 Kings': '2KI', '1 Chronicles': '1CH', '2 Chronicles': '2CH', Ezra: 'EZR',
  Nehemiah: 'NEH', Esther: 'EST', Job: 'JOB', Psalms: 'PSA', Proverbs: 'PRO',
  Ecclesiastes: 'ECC', 'Song of Solomon': 'SNG', Isaiah: 'ISA', Jeremiah: 'JER', Lamentations: 'LAM',
  Ezekiel: 'EZK', Daniel: 'DAN', Hosea: 'HOS', Joel: 'JOL', Amos: 'AMO',
  Obadiah: 'OBA', Jonah: 'JON', Micah: 'MIC', Nahum: 'NAM', Habakkuk: 'HAB',
  Zephaniah: 'ZEP', Haggai: 'HAG', Zechariah: 'ZEC', Malachi: 'MAL',
  Matthew: 'MAT', Mark: 'MRK', Luke: 'LUK', John: 'JHN', Acts: 'ACT',
  Romans: 'ROM', '1 Corinthians': '1CO', '2 Corinthians': '2CO', Galatians: 'GAL', Ephesians: 'EPH',
  Philippians: 'PHP', Colossians: 'COL', '1 Thessalonians': '1TH', '2 Thessalonians': '2TH', '1 Timothy': '1TI',
  '2 Timothy': '2TI', Titus: 'TIT', Philemon: 'PHM', Hebrews: 'HEB', James: 'JAS',
  '1 Peter': '1PE', '2 Peter': '2PE', '1 John': '1JN', '2 John': '2JN', '3 John': '3JN',
  Jude: 'JUD', Revelation: 'REV',
};

// Default to KJV
const DEFAULT_BIBLE_ID = 'de4e12af7f28f599-02';

export async function fetchChapter(book: string, chapter: number, bibleId = DEFAULT_BIBLE_ID): Promise<BibleVerse[]> {
  const bookId = BOOK_ID_MAP[book];
  if (!bookId) return [];

  const chapterId = `${bookId}.${chapter}`;
  const url = `${BASE_URL}/bibles/${bibleId}/chapters/${chapterId}/verses`;

  try {
    const res = await fetch(url, { headers: { 'api-key': API_KEY } });
    const json = await res.json();
    const versesRaw: { id: string; reference: string }[] = json.data ?? [];

    const verseTexts = await Promise.all(
      versesRaw.map(async (v) => {
        const r = await fetch(`${BASE_URL}/bibles/${bibleId}/verses/${v.id}?content-type=text&include-notes=false&include-titles=false`, {
          headers: { 'api-key': API_KEY },
        });
        const d = await r.json();
        const num = parseInt(v.id.split('.')[2], 10);
        const text = (d.data?.content ?? '').replace(/\n/g, ' ').trim();
        return { number: num, text };
      })
    );

    return verseTexts.sort((a, b) => a.number - b.number);
  } catch {
    return [];
  }
}
