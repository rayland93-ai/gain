import { useState, useEffect, useRef } from 'react';
import { View, Text, StyleSheet, SafeAreaView, ScrollView, TouchableOpacity, ActivityIndicator, KeyboardAvoidingView, Platform, TextInput, FlatList } from 'react-native';
import { useLocalSearchParams, router } from 'expo-router';
import { ChevronLeft, ChevronRight, MessageCircle, X, Send } from 'lucide-react-native';
import { Colors } from '@/constants/Colors';
import { fetchChapter, BibleVerse } from '@/lib/bible-api';
import { askStudyGuide, StudyMessage } from '@/lib/claude';
import { CHAPTER_COUNTS } from '@/constants/Bible';

export default function ChapterScreen() {
  const { book, chapter } = useLocalSearchParams<{ book: string; chapter: string }>();
  const bookName = decodeURIComponent(book);
  const chapterNum = parseInt(chapter, 10);
  const totalChapters = CHAPTER_COUNTS[bookName] ?? 1;

  const [verses, setVerses] = useState<BibleVerse[]>([]);
  const [loading, setLoading] = useState(true);
  const [showChat, setShowChat] = useState(false);
  const [messages, setMessages] = useState<StudyMessage[]>([]);
  const [input, setInput] = useState('');
  const [chatLoading, setChatLoading] = useState(false);
  const flatListRef = useRef<FlatList>(null);

  useEffect(() => {
    loadChapter();
  }, [book, chapter]);

  async function loadChapter() {
    setLoading(true);
    setVerses([]);
    const data = await fetchChapter(bookName, chapterNum);
    setVerses(data);
    setLoading(false);
  }

  async function sendMessage() {
    if (!input.trim() || chatLoading) return;
    const userMsg: StudyMessage = { role: 'user', content: input.trim() };
    const updated = [...messages, userMsg];
    setMessages(updated);
    setInput('');
    setChatLoading(true);
    const reply = await askStudyGuide(bookName, chapterNum, updated);
    setMessages([...updated, { role: 'assistant', content: reply }]);
    setChatLoading(false);
    setTimeout(() => flatListRef.current?.scrollToEnd({ animated: true }), 100);
  }

  return (
    <SafeAreaView style={styles.container}>
      <View style={styles.navBar}>
        <TouchableOpacity onPress={() => router.back()} style={styles.navBtn}>
          <ChevronLeft color={Colors.accent} size={24} />
        </TouchableOpacity>
        <View style={styles.navCenter}>
          <Text style={styles.navBook}>{bookName}</Text>
          <Text style={styles.navChapter}>Chapter {chapterNum}</Text>
        </View>
        <TouchableOpacity onPress={() => setShowChat(!showChat)} style={styles.chatBtn}>
          <MessageCircle color={showChat ? Colors.primary : Colors.accent} size={22} />
        </TouchableOpacity>
      </View>

      <View style={styles.chapterNav}>
        <TouchableOpacity
          disabled={chapterNum <= 1}
          onPress={() => router.replace(`/bible/${encodeURIComponent(bookName)}/${chapterNum - 1}`)}
          style={[styles.chapterNavBtn, chapterNum <= 1 && styles.chapterNavBtnDisabled]}
        >
          <ChevronLeft color={chapterNum <= 1 ? Colors.textMuted : Colors.accent} size={18} />
          <Text style={[styles.chapterNavText, chapterNum <= 1 && styles.chapterNavTextDisabled]}>Prev</Text>
        </TouchableOpacity>
        <Text style={styles.chapterNavLabel}>{chapterNum} / {totalChapters}</Text>
        <TouchableOpacity
          disabled={chapterNum >= totalChapters}
          onPress={() => router.replace(`/bible/${encodeURIComponent(bookName)}/${chapterNum + 1}`)}
          style={[styles.chapterNavBtn, chapterNum >= totalChapters && styles.chapterNavBtnDisabled]}
        >
          <Text style={[styles.chapterNavText, chapterNum >= totalChapters && styles.chapterNavTextDisabled]}>Next</Text>
          <ChevronRight color={chapterNum >= totalChapters ? Colors.textMuted : Colors.accent} size={18} />
        </TouchableOpacity>
      </View>

      {showChat ? (
        <KeyboardAvoidingView behavior={Platform.OS === 'ios' ? 'padding' : 'height'} style={styles.chatContainer}>
          <View style={styles.chatHeader}>
            <Text style={styles.chatHeaderTitle}>Study Guide — {bookName} {chapterNum}</Text>
            <TouchableOpacity onPress={() => setShowChat(false)}>
              <X color={Colors.textMuted} size={20} />
            </TouchableOpacity>
          </View>
          {messages.length === 0 && (
            <View style={styles.chatEmpty}>
              <Text style={styles.chatEmptyTitle}>Ask anything about this chapter</Text>
              <Text style={styles.chatEmptyText}>e.g. "What is the main theme?" or "Who are the key people?"</Text>
            </View>
          )}
          <FlatList
            ref={flatListRef}
            data={messages}
            keyExtractor={(_, i) => String(i)}
            contentContainerStyle={styles.chatMessages}
            renderItem={({ item }) => (
              <View style={[styles.bubble, item.role === 'user' ? styles.bubbleUser : styles.bubbleAI]}>
                <Text style={[styles.bubbleText, item.role === 'user' ? styles.bubbleTextUser : styles.bubbleTextAI]}>
                  {item.content}
                </Text>
              </View>
            )}
          />
          {chatLoading && (
            <View style={styles.typingRow}>
              <ActivityIndicator size="small" color={Colors.accent} />
              <Text style={styles.typingText}>Thinking...</Text>
            </View>
          )}
          <View style={styles.chatInputRow}>
            <TextInput
              style={styles.chatInput}
              placeholder="Ask about this chapter..."
              placeholderTextColor={Colors.textMuted}
              value={input}
              onChangeText={setInput}
              onSubmitEditing={sendMessage}
              returnKeyType="send"
            />
            <TouchableOpacity style={styles.sendBtn} onPress={sendMessage} disabled={!input.trim() || chatLoading}>
              <Send color={input.trim() ? Colors.primary : Colors.textMuted} size={18} />
            </TouchableOpacity>
          </View>
        </KeyboardAvoidingView>
      ) : (
        <ScrollView style={styles.verseScroll} contentContainerStyle={styles.verseContent}>
          {loading ? (
            <ActivityIndicator color={Colors.accent} size="large" style={{ marginTop: 60 }} />
          ) : (
            verses.map((v) => (
              <View key={v.number} style={styles.verseRow}>
                <Text style={styles.verseNumber}>{v.number}</Text>
                <Text style={styles.verseText}>{v.text}</Text>
              </View>
            ))
          )}
        </ScrollView>
      )}
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: Colors.background },
  navBar: { flexDirection: 'row', alignItems: 'center', paddingHorizontal: 16, paddingVertical: 12, borderBottomWidth: 1, borderBottomColor: Colors.border },
  navBtn: { padding: 4 },
  navCenter: { flex: 1, alignItems: 'center' },
  navBook: { color: Colors.text, fontWeight: '700', fontSize: 16 },
  navChapter: { color: Colors.textMuted, fontSize: 12 },
  chatBtn: { backgroundColor: Colors.accent, borderRadius: 20, padding: 8 },
  chapterNav: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', paddingHorizontal: 20, paddingVertical: 10, borderBottomWidth: 1, borderBottomColor: Colors.border },
  chapterNavBtn: { flexDirection: 'row', alignItems: 'center', gap: 4 },
  chapterNavBtnDisabled: { opacity: 0.4 },
  chapterNavText: { color: Colors.accent, fontWeight: '600', fontSize: 14 },
  chapterNavTextDisabled: { color: Colors.textMuted },
  chapterNavLabel: { color: Colors.textMuted, fontSize: 13 },
  verseScroll: { flex: 1 },
  verseContent: { padding: 20, paddingBottom: 60 },
  verseRow: { flexDirection: 'row', marginBottom: 14 },
  verseNumber: { color: Colors.accent, fontSize: 11, fontWeight: '700', marginRight: 10, marginTop: 3, minWidth: 20 },
  verseText: { flex: 1, color: Colors.text, fontSize: 17, lineHeight: 28 },
  chatContainer: { flex: 1 },
  chatHeader: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', padding: 16, borderBottomWidth: 1, borderBottomColor: Colors.border },
  chatHeaderTitle: { color: Colors.accent, fontWeight: '700', fontSize: 14 },
  chatEmpty: { padding: 24, alignItems: 'center', gap: 8 },
  chatEmptyTitle: { color: Colors.text, fontWeight: '600', fontSize: 15 },
  chatEmptyText: { color: Colors.textMuted, fontSize: 13, textAlign: 'center' },
  chatMessages: { padding: 16, gap: 12 },
  bubble: { maxWidth: '85%', borderRadius: 16, padding: 12 },
  bubbleUser: { alignSelf: 'flex-end', backgroundColor: Colors.accent },
  bubbleAI: { alignSelf: 'flex-start', backgroundColor: Colors.surface, borderWidth: 1, borderColor: Colors.border },
  bubbleText: { fontSize: 15, lineHeight: 22 },
  bubbleTextUser: { color: Colors.primary },
  bubbleTextAI: { color: Colors.text },
  typingRow: { flexDirection: 'row', alignItems: 'center', gap: 8, paddingHorizontal: 16, paddingBottom: 8 },
  typingText: { color: Colors.textMuted, fontSize: 13 },
  chatInputRow: { flexDirection: 'row', alignItems: 'center', padding: 12, borderTopWidth: 1, borderTopColor: Colors.border, gap: 10 },
  chatInput: { flex: 1, backgroundColor: Colors.surface, borderRadius: 20, paddingHorizontal: 16, paddingVertical: 10, color: Colors.text, fontSize: 15, borderWidth: 1, borderColor: Colors.border },
  sendBtn: { backgroundColor: Colors.accent, width: 40, height: 40, borderRadius: 20, alignItems: 'center', justifyContent: 'center' },
});
