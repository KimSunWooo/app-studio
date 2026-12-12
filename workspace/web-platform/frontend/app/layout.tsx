import type { Metadata } from 'next';
import './globals.css';
import { AuthGate } from '@/components/common';
export const metadata: Metadata = { title: 'App Studio · Development workspace', description: 'Local AI development and operations control plane' };
export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return <html lang="ko" suppressHydrationWarning><body><AuthGate>{children}</AuthGate></body></html>;
}
