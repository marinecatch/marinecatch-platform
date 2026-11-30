// src/pages/WhatsAppInbox.jsx
import { useEffect, useState } from 'react';
import { MessageCircle, Users, ArrowDownLeft, ArrowUpRight } from 'lucide-react';
import Layout from '../components/Layout';
import { getWhatsappConversations, getWhatsappConversation, getWhatsappOverview } from '../services/api';
import { Card, StatCard, color, font, space, radius } from '@marinecatch/design-system';

export default function WhatsAppInbox() {
  const [overview, setOverview]           = useState(null);
  const [conversations, setConversations] = useState([]);
  const [active, setActive]               = useState(null);
  const [messages, setMessages]           = useState([]);
  const [loading, setLoading]             = useState(true);

  useEffect(() => {
    Promise.all([getWhatsappOverview(), getWhatsappConversations()])
      .then(([o, c]) => {
        setOverview(o.data);
        setConversations(c.data.conversations || []);
        if (c.data.conversations?.length) openConversation(c.data.conversations[0].phone_number);
      }).catch(console.error).finally(() => setLoading(false));
  }, []);

  const openConversation = (phone) => {
    setActive(phone);
    getWhatsappConversation(phone).then(r => setMessages(r.data.messages || [])).catch(console.error);
  };

  return (
    <Layout title="WhatsApp Inbox" subtitle="Conversation log across buyers, fishers & leads">
      {loading ? (
        <div style={{ textAlign: 'center', padding: 40, color: color.textMuted }}>Loading conversations...</div>
      ) : (
        <>
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: space(4), marginBottom: space(6) }}>
            <StatCard label="Total Messages" value={overview.total_messages} icon={MessageCircle} />
            <StatCard label="Conversations" value={overview.total_conversations} icon={Users} />
            <StatCard label="Inbound" value={overview.inbound} icon={ArrowDownLeft} tone="success" />
            <StatCard label="Outbound" value={overview.outbound} icon={ArrowUpRight} tone="accent" />
          </div>

          <div style={{ display: 'flex', gap: space(4), height: 560 }}>
            <Card padded={false} style={{ width: 300, flexShrink: 0, overflowY: 'auto' }}>
              {conversations.map(c => {
                const isActive = active === c.phone_number;
                return (
                  <div key={c.phone_number} onClick={() => openConversation(c.phone_number)}
                    style={{
                      padding: '12px 16px', cursor: 'pointer', borderBottom: `1px solid ${color.border}`,
                      borderLeft: isActive ? `3px solid ${color.primary}` : '3px solid transparent',
                      background: isActive ? color.infoBg : 'transparent',
                      transition: 'background 0.12s ease',
                    }}
                    onMouseEnter={e => { if (!isActive) e.currentTarget.style.background = color.surfaceSunken; }}
                    onMouseLeave={e => { if (!isActive) e.currentTarget.style.background = 'transparent'; }}
                  >
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'baseline' }}>
                      <span style={{ fontWeight: 700, fontSize: 13, color: color.text }}>{c.sender_name || c.phone_number}</span>
                      <span style={{ fontSize: 10, color: color.textFaint, textTransform: 'uppercase', letterSpacing: '0.04em' }}>{c.user_role}</span>
                    </div>
                    <div style={{ fontSize: 12, color: color.textMuted, whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis', marginTop: 3 }}>
                      {c.direction === 'inbound' ? '← ' : '→ '}{c.last_message}
                    </div>
                  </div>
                );
              })}
              {conversations.length === 0 && <div style={{ padding: 16, color: color.textFaint, fontSize: 13 }}>No conversations yet.</div>}
            </Card>

            <Card padded={false} style={{ flex: 1, display: 'flex', flexDirection: 'column', padding: space(4), overflowY: 'auto' }}>
              {active ? (
                messages.map((m, i) => {
                  const inbound = m.direction === 'inbound';
                  return (
                    <div key={i} style={{
                      alignSelf: inbound ? 'flex-start' : 'flex-end',
                      background: inbound ? color.surfaceSunken : color.primary,
                      color: inbound ? color.text : '#fff',
                      padding: '9px 13px', borderRadius: radius.md, marginBottom: space(2),
                      maxWidth: '70%', fontSize: 13.5, fontFamily: font.body,
                    }}>
                      <div>{m.message_text}</div>
                      <div style={{ fontSize: 10.5, opacity: 0.7, marginTop: 4 }}>
                        {m.created_at ? new Date(m.created_at).toLocaleString() : ''}
                      </div>
                    </div>
                  );
                })
              ) : (
                <div style={{ color: color.textFaint, textAlign: 'center', marginTop: 40 }}>Select a conversation</div>
              )}
            </Card>
          </div>
        </>
      )}
    </Layout>
  );
}
