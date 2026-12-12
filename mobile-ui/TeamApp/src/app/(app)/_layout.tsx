import AppTabs from '@/components/app-tabs';
import { Redirect } from 'expo-router';
import { isAuthenticated } from '@/services/auth';

export default function AppLayout() {
  // Guard every nested app route so deep links cannot bypass login.
  if (!isAuthenticated()) {
    return <Redirect href="/login" />;
  }

  return <AppTabs />;
}
