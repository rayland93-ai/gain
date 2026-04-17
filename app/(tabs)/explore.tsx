import { View, Text, StyleSheet, SafeAreaView, FlatList, TouchableOpacity, ScrollView } from 'react-native';
import { router } from 'expo-router';
import { Colors } from '@/constants/Colors';

const TOPICS = [
  { id: '1', title: 'Hope', emoji: '🌅', verses: ['Romans 15:13', 'Jeremiah 29:11', 'Psalm 31:24'] },
  { id: '2', title: 'Anxiety & Peace', emoji: '🕊️', verses: ['Philippians 4:6-7', 'John 14:27', 'Isaiah 41:10'] },
  { id: '3', title: 'Forgiveness', emoji: '🤍', verses: ['Ephesians 4:32', 'Colossians 3:13', 'Matthew 6:14'] },
  { id: '4', title: 'Faith', emoji: '✝️', verses: ['Hebrews 11:1', 'Romans 10:17', 'Matthew 17:20'] },
  { id: '5', title: 'Love', emoji: '❤️', verses: ['1 Corinthians 13:4-7', 'John 3:16', '1 John 4:19'] },
  { id: '6', title: 'Strength', emoji: '💪', verses: ['Philippians 4:13', 'Isaiah 40:31', 'Psalm 46:1'] },
  { id: '7', title: 'Wisdom', emoji: '📖', verses: ['James 1:5', 'Proverbs 3:5-6', 'Psalm 111:10'] },
  { id: '8', title: 'Prayer', emoji: '🙏', verses: ['1 Thessalonians 5:17', 'Matthew 6:9-13', 'James 5:16'] },
  { id: '9', title: 'Healing', emoji: '🌿', verses: ['Psalm 147:3', 'Jeremiah 17:14', 'James 5:14-15'] },
  { id: '10', title: 'Grief & Loss', emoji: '🌧️', verses: ['Matthew 5:4', 'Psalm 34:18', 'Revelation 21:4'] },
];

const FEATURED = [
  { title: 'Verse of the Day', verse: '"For I know the plans I have for you," declares the Lord...', ref: 'Jeremiah 29:11', color: '#c9a96e' },
  { title: 'Weekly Theme: Courage', verse: '"Be strong and courageous. Do not be afraid..."', ref: 'Joshua 1:9', color: '#7c3aed' },
];

export default function ExploreScreen() {
  return (
    <SafeAreaView style={styles.container}>
      <ScrollView showsVerticalScrollIndicator={false}>
        <View style={styles.header}>
          <Text style={styles.title}>Explore</Text>
        </View>

        <Text style={styles.sectionLabel}>Featured</Text>
        <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={styles.featuredRow}>
          {FEATURED.map((item, i) => (
            <View key={i} style={[styles.featuredCard, { borderColor: item.color }]}>
              <Text style={[styles.featuredCardLabel, { color: item.color }]}>{item.title}</Text>
              <Text style={styles.featuredCardVerse}>"{item.verse}"</Text>
              <Text style={styles.featuredCardRef}>{item.ref}</Text>
            </View>
          ))}
        </ScrollView>

        <Text style={styles.sectionLabel}>Topics</Text>
        <FlatList
          data={TOPICS}
          keyExtractor={(item) => item.id}
          numColumns={2}
          scrollEnabled={false}
          contentContainerStyle={styles.topicsGrid}
          renderItem={({ item }) => (
            <TouchableOpacity style={styles.topicCard}>
              <Text style={styles.topicEmoji}>{item.emoji}</Text>
              <Text style={styles.topicTitle}>{item.title}</Text>
              <Text style={styles.topicVerseCount}>{item.verses.length} verses</Text>
              <View style={styles.topicVerseList}>
                {item.verses.map((v, i) => (
                  <Text key={i} style={styles.topicVerse}>{v}</Text>
                ))}
              </View>
            </TouchableOpacity>
          )}
        />
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: Colors.background },
  header: { paddingHorizontal: 20, paddingTop: 16, paddingBottom: 8 },
  title: { fontSize: 26, fontWeight: '700', color: Colors.accent },
  sectionLabel: { color: Colors.textMuted, fontSize: 12, fontWeight: '700', letterSpacing: 1.2, textTransform: 'uppercase', paddingHorizontal: 20, marginBottom: 10, marginTop: 20 },
  featuredRow: { paddingHorizontal: 20, gap: 12 },
  featuredCard: { width: 260, backgroundColor: Colors.surface, borderRadius: 16, padding: 18, borderWidth: 1 },
  featuredCardLabel: { fontSize: 11, fontWeight: '700', letterSpacing: 1, textTransform: 'uppercase', marginBottom: 8 },
  featuredCardVerse: { color: Colors.text, fontSize: 14, lineHeight: 20, fontStyle: 'italic', marginBottom: 8 },
  featuredCardRef: { color: Colors.textMuted, fontSize: 12, fontWeight: '600' },
  topicsGrid: { paddingHorizontal: 12 },
  topicCard: { flex: 1, margin: 6, backgroundColor: Colors.surface, borderRadius: 14, padding: 14, borderWidth: 1, borderColor: Colors.border },
  topicEmoji: { fontSize: 24, marginBottom: 6 },
  topicTitle: { color: Colors.text, fontWeight: '700', fontSize: 15, marginBottom: 4 },
  topicVerseCount: { color: Colors.textMuted, fontSize: 11, marginBottom: 8 },
  topicVerseList: { gap: 2 },
  topicVerse: { color: Colors.textSecondary, fontSize: 11 },
});
