import { useState, useEffect } from 'react';
import { View, Text, StyleSheet, SafeAreaView, FlatList, TouchableOpacity, TextInput, Modal, KeyboardAvoidingView, Platform } from 'react-native';
import { Heart, Plus, X, HandHelping } from 'lucide-react-native';
import { Colors } from '@/constants/Colors';
import { supabase } from '@/lib/supabase';

type PrayerRequest = {
  id: string;
  content: string;
  created_at: string;
  prayer_count: number;
};

export default function PrayerScreen() {
  const [requests, setRequests] = useState<PrayerRequest[]>([]);
  const [showModal, setShowModal] = useState(false);
  const [newRequest, setNewRequest] = useState('');
  const [praying, setPraying] = useState<Set<string>>(new Set());
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    fetchRequests();
    const subscription = supabase
      .channel('prayer_requests')
      .on('postgres_changes', { event: '*', schema: 'public', table: 'prayer_requests' }, fetchRequests)
      .subscribe();
    return () => { supabase.removeChannel(subscription); };
  }, []);

  async function fetchRequests() {
    const { data } = await supabase
      .from('prayer_requests')
      .select('*')
      .order('created_at', { ascending: false });
    if (data) setRequests(data);
    setLoading(false);
  }

  async function submitRequest() {
    if (!newRequest.trim()) return;
    await supabase.from('prayer_requests').insert({ content: newRequest.trim(), prayer_count: 0 });
    setNewRequest('');
    setShowModal(false);
  }

  async function prayFor(id: string) {
    if (praying.has(id)) return;
    setPraying((prev) => new Set(prev).add(id));
    await supabase.from('prayer_requests').update({ prayer_count: (requests.find((r) => r.id === id)?.prayer_count ?? 0) + 1 }).eq('id', id);
    fetchRequests();
  }

  return (
    <SafeAreaView style={styles.container}>
      <View style={styles.header}>
        <View>
          <Text style={styles.title}>Prayer Wall</Text>
          <Text style={styles.subtitle}>Anonymous · Lift each other up</Text>
        </View>
        <TouchableOpacity style={styles.addBtn} onPress={() => setShowModal(true)}>
          <Plus color={Colors.primary} size={20} />
        </TouchableOpacity>
      </View>

      {loading ? (
        <View style={styles.empty}><Text style={styles.emptyText}>Loading prayers...</Text></View>
      ) : requests.length === 0 ? (
        <View style={styles.empty}>
          <HandHelping color={Colors.textMuted} size={48} />
          <Text style={styles.emptyText}>No prayer requests yet.</Text>
          <Text style={styles.emptySubText}>Be the first to share.</Text>
        </View>
      ) : (
        <FlatList
          data={requests}
          keyExtractor={(item) => item.id}
          contentContainerStyle={styles.list}
          renderItem={({ item }) => (
            <View style={styles.card}>
              <Text style={styles.cardText}>{item.content}</Text>
              <View style={styles.cardFooter}>
                <Text style={styles.cardTime}>{new Date(item.created_at).toLocaleDateString()}</Text>
                <TouchableOpacity style={[styles.prayBtn, praying.has(item.id) && styles.prayBtnActive]} onPress={() => prayFor(item.id)}>
                  <Heart color={praying.has(item.id) ? '#fff' : Colors.prayerPurple} size={14} fill={praying.has(item.id) ? '#fff' : 'transparent'} />
                  <Text style={[styles.prayBtnText, praying.has(item.id) && styles.prayBtnTextActive]}>
                    {item.prayer_count} Praying
                  </Text>
                </TouchableOpacity>
              </View>
            </View>
          )}
        />
      )}

      <Modal visible={showModal} animationType="slide" transparent>
        <KeyboardAvoidingView behavior={Platform.OS === 'ios' ? 'padding' : undefined} style={styles.modalOverlay}>
          <View style={styles.modalSheet}>
            <View style={styles.modalHeader}>
              <Text style={styles.modalTitle}>Share a Prayer Request</Text>
              <TouchableOpacity onPress={() => setShowModal(false)}>
                <X color={Colors.text} size={22} />
              </TouchableOpacity>
            </View>
            <Text style={styles.modalSubtitle}>This will be shared anonymously with the community.</Text>
            <TextInput
              style={styles.textArea}
              placeholder="Write your prayer request here..."
              placeholderTextColor={Colors.textMuted}
              value={newRequest}
              onChangeText={setNewRequest}
              multiline
              numberOfLines={5}
              textAlignVertical="top"
            />
            <TouchableOpacity style={styles.submitBtn} onPress={submitRequest}>
              <Text style={styles.submitBtnText}>Post Anonymously</Text>
            </TouchableOpacity>
          </View>
        </KeyboardAvoidingView>
      </Modal>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: Colors.background },
  header: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', paddingHorizontal: 20, paddingTop: 16, paddingBottom: 16 },
  title: { fontSize: 26, fontWeight: '700', color: Colors.accent },
  subtitle: { color: Colors.textMuted, fontSize: 12, marginTop: 2 },
  addBtn: { backgroundColor: Colors.accent, width: 40, height: 40, borderRadius: 20, alignItems: 'center', justifyContent: 'center' },
  list: { paddingHorizontal: 20 },
  card: { backgroundColor: Colors.surface, borderRadius: 14, padding: 16, marginBottom: 12, borderWidth: 1, borderColor: Colors.border },
  cardText: { color: Colors.text, fontSize: 15, lineHeight: 22, marginBottom: 12 },
  cardFooter: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between' },
  cardTime: { color: Colors.textMuted, fontSize: 12 },
  prayBtn: { flexDirection: 'row', alignItems: 'center', gap: 6, backgroundColor: Colors.surfaceLight, paddingHorizontal: 12, paddingVertical: 6, borderRadius: 20, borderWidth: 1, borderColor: Colors.prayerPurple },
  prayBtnActive: { backgroundColor: Colors.prayerPurple, borderColor: Colors.prayerPurple },
  prayBtnText: { color: Colors.prayerPurple, fontSize: 12, fontWeight: '600' },
  prayBtnTextActive: { color: '#fff' },
  empty: { flex: 1, alignItems: 'center', justifyContent: 'center', gap: 12 },
  emptyText: { color: Colors.textSecondary, fontSize: 16 },
  emptySubText: { color: Colors.textMuted, fontSize: 13 },
  modalOverlay: { flex: 1, backgroundColor: 'rgba(0,0,0,0.6)', justifyContent: 'flex-end' },
  modalSheet: { backgroundColor: Colors.surface, borderTopLeftRadius: 24, borderTopRightRadius: 24, padding: 24, paddingBottom: 40 },
  modalHeader: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', marginBottom: 8 },
  modalTitle: { fontSize: 18, fontWeight: '700', color: Colors.text },
  modalSubtitle: { color: Colors.textMuted, fontSize: 13, marginBottom: 16 },
  textArea: { backgroundColor: Colors.surfaceLight, borderRadius: 12, padding: 14, color: Colors.text, fontSize: 15, minHeight: 120, borderWidth: 1, borderColor: Colors.border, marginBottom: 16 },
  submitBtn: { backgroundColor: Colors.prayerPurple, borderRadius: 12, paddingVertical: 14, alignItems: 'center' },
  submitBtnText: { color: '#fff', fontWeight: '700', fontSize: 16 },
});
