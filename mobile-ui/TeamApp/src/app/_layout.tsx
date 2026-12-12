import { DefaultTheme, Stack, ThemeProvider } from 'expo-router';
import * as SplashScreen from 'expo-splash-screen';
import { ActivityIndicator, StyleSheet, View } from 'react-native';
import { useEffect, useState } from 'react';

import { restoreAuthToken } from '@/services/auth';
import { loadAccounts } from '@/services/account-store';

SplashScreen.preventAutoHideAsync();

// Restore persisted app state before mounting the router so protected routes
// do not render against an empty or stale authentication/account store.
export default function RootLayout() {
  const [isAuthReady, setIsAuthReady] = useState(false);

  useEffect(() => {
    let isMounted = true;
    // Auth and account hydration can happen in parallel during app startup.
    Promise.all([restoreAuthToken(), loadAccounts()]).finally(() => {
      if (isMounted) {
        setIsAuthReady(true);
      }
    });

    return () => {
      isMounted = false;
    };
  }, []);

  if (!isAuthReady) {
    // Keep the loading state visible until both stores finish restoring.
    return (
      <View style={styles.loadingContainer}>
        <ActivityIndicator accessibilityLabel="Restoring login" />
      </View>
    );
  }

  return (
    <ThemeProvider value={DefaultTheme}>
      <Stack screenOptions={{ headerShown: false }} />
    </ThemeProvider>
  );
}

const styles = StyleSheet.create({
  loadingContainer: {
    flex: 1,
    alignItems: 'center',
    justifyContent: 'center',
  },
});
