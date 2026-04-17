import { useState } from 'react';
import { View, Text, StyleSheet, SafeAreaView, FlatList, TouchableOpacity, Modal, ScrollView } from 'react-native';
import { CheckCircle, Circle, ChevronRight, X } from 'lucide-react-native';
import { Colors } from '@/constants/Colors';

const PLANS = [
  {
    id: '1',
    title: 'Bible in a Year',
    description: 'Read through the entire Bible in 365 days.',
    duration: 365,
    category: 'Reading',
    color: '#c9a96e',
  },
  {
    id: '2',
    title: 'New Testament in 90 Days',
    description: 'A focused journey through the New Testament.',
    duration: 90,
    category: 'Reading',
    color: '#7c3aed',
  },
  {
    id: '3',
    title: 'Psalms & Proverbs',
    description: 'Daily wisdom from Psalms and Proverbs over 60 days.',
    duration: 60,
    category: 'Wisdom',
    color: '#0ea5e9',
  },
  {
    id: '4',
    title: 'Life of Jesus',
    description: 'Follow the life of Jesus through the four Gospels.',
    duration: 40,
    category: 'Topical',
    color: '#10b981',
  },
  {
    id: '5',
    title: 'Anxiety & Peace',
    description: 'Scripture passages on finding peace in troubled times.',
    duration: 21,
    category: 'Topical',
    color: '#f59e0b',
  },
  {
    id: '6',
    title: 'Faith & Trust',
    description: 'Build your faith with key verses on trusting God.',
    duration: 14,
    category: 'Topical',
    color: '#ef4444',
  },
];

const CATEGORIES = ['All', 'Reading', 'Wisdom', 'Topical'];

export default function PlansScreen() {
  const [activeCategory, setActiveCategory] = useState('All');
  const [enrolledPlans, setEnrolledPlans] = useState<string[]>([]);
  const [selectedPlan, setSelectedPlan] = useState<typeof PLANS[0] | null>(null);

  const filtered = activeCategory === 'All' ? PLANS : PLANS.filter((p) => p.category === activeCategory);

  const toggleEnroll = (id: string) => {
    setEnrolledPlans((prev) => prev.includes(id) ? prev.filter((p) => p !== id) : [...prev, id]);
  };

  return (
    <SafeAreaView style={styles.container}>
      <View style={styles.header}>
        <Text style={styles.title}>Bible Plans</Text>
        <Text style={styles.subtitle}>{enrolledPlans.length} active</Text>
      </View>

      <ScrollView horizontal showsHorizontalScrollIndicator={false} style={styles.categoryRow} contentContainerStyle={{ paddingHorizontal: 20 }}>
        {CATEGORIES.map((c) => (
          <TouchableOpacity
            key={c}
            style={[styles.categoryChip, activeCategory === c && styles.categoryChipActive]}
            onPress={() => setActiveCategory(c)}
          >
            <Text style={[styles.categoryChipText, activeCategory === c && styles.categoryChipTextActive]}>{c}</Text>
          </TouchableOpacity>
        ))}
      </ScrollView>

      <FlatList
        data={filtered}
        keyExtractor={(item) => item.id}
        contentContainerStyle={styles.list}
        renderItem={({ item }) => (
          <TouchableOpacity style={styles.planCard} onPress={() => setSelectedPlan(item)}>
            <View style={[styles.planAccent, { backgroundColor: item.color }]} />
            <View style={styles.planContent}>
              <View style={styles.planHeader}>
                <Text style={styles.planTitle}>{item.title}</Text>
                <TouchableOpacity onPress={() => toggleEnroll(item.id)}>
                  {enrolledPlans.includes(item.id)
                    ? <CheckCircle color={Colors.accent} size={22} />
                    : <Circle color={Colors.textMuted} size={22} />}
                </TouchableOpacity>
              </View>
              <Text style={styles.planDesc}>{item.description}</Text>
              <View style={styles.planMeta}>
                <Text style={styles.planMetaText}>{item.duration} days</Text>
                <Text style={styles.planMetaDot}>·</Text>
                <Text style={styles.planMetaText}>{item.category}</Text>
                <ChevronRight color={Colors.textMuted} size={16} style={{ marginLeft: 'auto' }} />
              </View>
            </View>
          </TouchableOpacity>
        )}
      />

      <Modal visible={!!selectedPlan} animationType="slide" transparent>
        <View style={styles.modalOverlay}>
          <View style={styles.modalSheet}>
            <TouchableOpacity style={styles.modalClose} onPress={() => setSelectedPlan(null)}>
              <X color={Colors.text} size={22} />
            </TouchableOpacity>
            {selectedPlan && (
              <>
                <View style={[styles.modalAccent, { backgroundColor: selectedPlan.color }]} />
                <Text style={styles.modalTitle}>{selectedPlan.title}</Text>
                <Text style={styles.modalDesc}>{selectedPlan.description}</Text>
                <Text style={styles.modalMeta}>{selectedPlan.duration} days · {selectedPlan.category}</Text>
                <TouchableOpacity
                  style={[styles.enrollBtn, enrolledPlans.includes(selectedPlan.id) && styles.enrollBtnActive]}
                  onPress={() => { toggleEnroll(selectedPlan.id); setSelectedPlan(null); }}
                >
                  <Text style={styles.enrollBtnText}>
                    {enrolledPlans.includes(selectedPlan.id) ? 'Leave Plan' : 'Start Plan'}
                  </Text>
                </TouchableOpacity>
              </>
            )}
          </View>
        </View>
      </Modal>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: Colors.background },
  header: { flexDirection: 'row', alignItems: 'baseline', justifyContent: 'space-between', paddingHorizontal: 20, paddingTop: 16, paddingBottom: 8 },
  title: { fontSize: 26, fontWeight: '700', color: Colors.accent },
  subtitle: { color: Colors.textMuted, fontSize: 13 },
  categoryRow: { marginBottom: 12 },
  categoryChip: { paddingHorizontal: 16, paddingVertical: 8, borderRadius: 20, backgroundColor: Colors.surface, marginRight: 8, borderWidth: 1, borderColor: Colors.border },
  categoryChipActive: { backgroundColor: Colors.accent, borderColor: Colors.accent },
  categoryChipText: { color: Colors.textMuted, fontWeight: '600', fontSize: 13 },
  categoryChipTextActive: { color: Colors.primary },
  list: { paddingHorizontal: 20 },
  planCard: { flexDirection: 'row', backgroundColor: Colors.surface, borderRadius: 14, marginBottom: 12, overflow: 'hidden', borderWidth: 1, borderColor: Colors.border },
  planAccent: { width: 5 },
  planContent: { flex: 1, padding: 14 },
  planHeader: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', marginBottom: 6 },
  planTitle: { color: Colors.text, fontWeight: '700', fontSize: 16, flex: 1, marginRight: 8 },
  planDesc: { color: Colors.textSecondary, fontSize: 13, marginBottom: 10, lineHeight: 19 },
  planMeta: { flexDirection: 'row', alignItems: 'center' },
  planMetaText: { color: Colors.textMuted, fontSize: 12 },
  planMetaDot: { color: Colors.textMuted, marginHorizontal: 6 },
  modalOverlay: { flex: 1, backgroundColor: 'rgba(0,0,0,0.6)', justifyContent: 'flex-end' },
  modalSheet: { backgroundColor: Colors.surface, borderTopLeftRadius: 24, borderTopRightRadius: 24, padding: 28, paddingBottom: 40 },
  modalClose: { alignSelf: 'flex-end', marginBottom: 12 },
  modalAccent: { width: 40, height: 4, borderRadius: 2, marginBottom: 16 },
  modalTitle: { fontSize: 22, fontWeight: '700', color: Colors.text, marginBottom: 10 },
  modalDesc: { color: Colors.textSecondary, fontSize: 15, lineHeight: 22, marginBottom: 12 },
  modalMeta: { color: Colors.textMuted, fontSize: 13, marginBottom: 24 },
  enrollBtn: { backgroundColor: Colors.accent, borderRadius: 12, paddingVertical: 14, alignItems: 'center' },
  enrollBtnActive: { backgroundColor: Colors.surfaceLight, borderWidth: 1, borderColor: Colors.border },
  enrollBtnText: { color: Colors.primary, fontWeight: '700', fontSize: 16 },
});
