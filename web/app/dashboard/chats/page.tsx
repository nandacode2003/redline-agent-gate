import type { Metadata } from 'next';
import ChatPage from '@/components/ChatPage';

export const metadata: Metadata = { title: 'Chats' };

export default function Chats() {
  return <ChatPage id="085" />;
}
