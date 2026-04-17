import { useState } from 'react';
import { View, Text, StyleSheet, SafeAreaView, TextInput, FlatList, TouchableOpacity, ScrollView } from 'react-native';
import { router } from 'expo-router';
import { Search } from 'lucide-react-native';
import { Colors } from '@/constants/Colors';
import { OLD_TESTAMENT, NEW_TESTAMENT, BIBLE_TRANSLATIONS } from '@/constants/Bible';

export default function BibleScreen() {
  const [search, setSearch] = useState('');
  const [selectedTranslation, setSelectedTranslation] = useState(BIBLE_TRANSLATIONS[0]);
  const [showTranslations, setShowTranslations] = useState(false);
  const [activeSection, setActiveSection] = useState<'OT' | 'NT'>('OT');

  const books = activeSection === 'OT' ? OLD_TESTAMENT : NEW_TESTAMENT;
  const filtered = books.filter((b) => b.toLowerCase().includes(search.toLowerCase()));

  return (
    <SafeAreaView style={styles.container}>
      <View style={styles.header}>
        <Text style={styles.title}>Gain Bible</Text>
        <TouchableOpacity onPress={() => setShowTranslations(!showTranslations)} style={styles.translationBadge}>
          <Text style={styles.translationText}>{selectedTranslation.abbreviation}</Text>
        </TouchableOpacity>
      </View>

      {showTranslations && (
        <View style={styles.translationDropdown}>
          {BIBLE_TRANSLATIONS.map((t) => (
            <TouchableOpacity
              key={t.id}
              style={[styles.translationItem, selectedTranslation.id === t.id && styles.translationItemActive]}
              onPress={() => { setSelectedTranslation(t); setShowTranslations(false); }}
            >
              <Text style={styles.translationItemText}>{t.name}</Text>
              <Text style={styles.translationItemSub}>{t.language}</Text>
            </TouchableOpacity>
          ))}
        </View>
      )}

      <View style={styles.searchRow}>
        <Search color={Colors.textMuted} size={18} style={styles.searchIcon} />
        <TextInput
          style={styles.searchInput}
          placeholder="Search books..."
          placeholderTextColor={Colors.textMuted}
          value={search}
          onChangeText={setSearch}
        />
      </View>

      <View style={styles.sectionTabs}>
        {(['OT', 'NT'] as const).map((s) => (
          <TouchableOpacity
            key={s}
            style={[styles.sectionTab, activeSection === s && styles.sectionTabActive]}
            onPress={() => setActiveSection(s)}
          >
            <Text style={[styles.sectionTabText, activeSection === s && styles.sectionTabTextActive]}>
              {s === 'OT' ? 'Old Testament' : 'New Testament'}
            </Text>
          </TouchableOpacity>
        ))}
      </View>

      <FlatList
        data={filtered}
        keyExtractor={(item) => item}
        numColumns={2}
        contentContainerStyle={styles.bookGrid}
        renderItem={({ item }) => (
          <TouchableOpacity
            style={styles.bookCard}
            onPress={() => router.push(`/bible/${encodeURIComponent(item)}/1`)}
          >
            <Text style={styles.bookName}>{item}</Text>
          </TouchableOpacity>
        )}
      />
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: Colors.background },
  header: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', paddingHorizontal: 20, paddingTop: 16, paddingBottom: 8 },
  title: { fontSize: 26, fontWeight: '700', color: Colors.accent },
  translationBadge: { backgroundColor: Colors.surfaceLight, borderRadius: 8, paddingHorizontal: 12, paddingVertical: 6 },
  translationText: { color: Colors.accent, fontWeight: '600', fontSize: 13 },
  translationDropdown: { backgroundColor: Colors.surface, marginHorizontal: 20, borderRadius: 12, borderWidth: 1, borderColor: Colors.border, overflow: 'hidden' },
  translationItem: { padding: 14, borderBottomWidth: 1, borderBottomColor: Colors.border },
  translationItemActive: { backgroundColor: Colors.surfaceLight },
  translationItemText: { color: Colors.text, fontWeight: '600' },
  translationItemSub: { color: Colors.textMuted, fontSize: 12, marginTop: 2 },
  searchRow: { flexDirection: 'row', alignItems: 'center', backgroundColor: Colors.surface, marginHorizontal: 20, marginVertical: 12, borderRadius: 10, paddingHorizontal: 12, borderWidth: 1, borderColor: Colors.border },
  searchIcon: { marginRight: 8 },
  searchInput: { flex: 1, color: Colors.text, fontSize: 15, paddingVertical: 10 },
  sectionTabs: { flexDirection: 'row', marginHorizontal: 20, marginBottom: 12, backgroundColor: Colors.surface, borderRadius: 10, padding: 4 },
  sectionTab: { flex: 1, paddingVertical: 8, borderRadius: 8, alignItems: 'center' },
  sectionTabActive: { backgroundColor: Colors.accent },
  sectionTabText: { color: Colors.textMuted, fontWeight: '600', fontSize: 13 },
  sectionTabTextActive: { color: Colors.primary },
  bookGrid: { paddingHorizontal: 12 },
  bookCard: { flex: 1, margin: 6, backgroundColor: Colors.surface, borderRadius: 12, padding: 16, borderWidth: 1, borderColor: Colors.border },
  bookName: { color: Colors.text, fontWeight: '600', fontSize: 14 },
});
