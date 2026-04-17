import { useEffect } from 'react';
import { Stack } from 'expo-router';
import { StatusBar } from 'expo-status-bar';
import * as SplashScreen from 'expo-splash-screen';
import 'react-native-url-polyfill/auto';

SplashScreen.preventAutoHideAsync();

export default function RootLayout() {
  useEffect(() => {
    SplashScreen.hideAsync();
  }, []);

  return (
    <>
      <StatusBar style="light" />
      <Stack screenOptions={{ headerShown: false }}>
        <Stack.Screen name="(tabs)" />
        <Stack.Screen
          name="bible/[book]/[chapter]"
          options={{ headerShown: true, headerStyle: { backgroundColor: '#1a1a2e' }, headerTintColor: '#c9a96e', headerBackTitle: '' }}
        />
      </Stack>
    </>
  );
}
