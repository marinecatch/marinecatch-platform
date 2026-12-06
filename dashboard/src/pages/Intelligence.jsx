// src/pages/Intelligence.jsx
import { useEffect, useState } from 'react';
import { ChevronDown, ChevronRight } from 'lucide-react';
import Layout from '../components/Layout';
import {
  getCountries, getAdminGeographyTree, getLandingSites, getIntelSpecies, getDataQuality,
} from '../services/api';
import { Card, StatCard, Tabs, DataTable, Badge, color, font, space, inputStyle } from '@marinecatch/design-system';
import { MapPin, Fish, Database, CheckCircle2, Navigation, AlertTriangle, FileWarning, Layers } from 'lucide-react';

const TABS = ['Overview', 'Geography', 'Landing Sites', 'Species'];

function TreeNode({ node, depth = 0 }) {
  const [open, setOpen] = useState(depth < 1);
  const hasChildren = node.children && node.children.length > 0;
  return (
    <div>
      <div
        onClick={() => hasChildren && setOpen(!open)}
        style={{
          padding: '7px 8px', paddingLeft: 8 + depth * 18, cursor: hasChildren ? 'pointer' : 'default',
          fontSize: 13, display: 'flex', alignItems: 'center', gap: 6, borderRadius: 6,
        }}
      >
        {hasChildren ? (open ? <ChevronDown size={13} color={color.textFaint} /> : <ChevronRight size={13} color={color.textFaint} />) : <span style={{ width: 13 }} />}
        <span style={{ fontWeight: depth === 0 ? 700 : 500, color: depth === 0 ? color.ink : color.text }}>{node.name}</span>
        <span style={{ fontSize: 11, color: color.textFaint }}>{node.type}</span>
      </div>
      {hasChildren && open && node.children.map(c => <TreeNode key={c.id} node={c} depth={depth + 1} />)}
    </div>
  );
}

export default function Intelligence() {
  const [tab, setTab]           = useState(TABS[0]);
  const [countries, setCountries] = useState([]);
  const [country, setCountry]   = useState('KEN');
  const [tree, setTree]         = useState([]);
  const [sites, setSites]       = useState([]);
  const [species, setSpecies]   = useState([]);
  const [quality, setQuality]   = useState(null);
  const [loading, setLoading]   = useState(true);

  const COUNTRY_NAMES = { KEN: 'Kenya', TZA: 'Tanzania', SOM: 'Somalia' };

  useEffect(() => {
    getCountries().then(r => setCountries(r.data.countries?.length ? r.data.countries : ['KEN', 'TZA']))
      .catch(() => setCountries(['KEN', 'TZA']));
    getDataQuality().then(r => setQuality(r.data)).catch(() => {});
  }, []);

  useEffect(() => {
    setLoading(true);
    Promise.all([
      getAdminGeographyTree({ country }).catch(() => ({ data: { tree: [] } })),
      // Note: landing-sites/species aren't filterable by country on the backend yet —
      // this shows the full catalogue regardless of the selected tab.
      getLandingSites().catch(() => ({ data: { landing_sites: [] } })),
      getIntelSpecies().catch(() => ({ data: { species: [] } })),
    ]).then(([t, s, sp]) => {
      setTree(t.data.tree || []);
      setSites(s.data.landing_sites || s.data.sites || []);
      setSpecies(sp.data.species || []);
    }).finally(() => setLoading(false));
  }, [country]);

  const siteCols = [
    { key: 'name', label: 'Name', render: r => <span style={{ fontWeight: 600 }}>{r.name}</span> },
    { key: 'site_type', label: 'Type', render: r => r.site_type || '—' },
    { key: 'admin_region', label: 'County/Region', render: r => r.admin_region || r.county || '—' },
    { key: 'verification_status', label: 'Verification', render: r => (
      <Badge tone={r.verification_status?.startsWith('VERIFIED') ? 'success' : 'warning'}>{r.verification_status || 'UNKNOWN'}</Badge>
    ) },
    { key: 'coords', label: 'Coordinates', render: r => r.latitude ? `${r.latitude.toFixed(3)}, ${r.longitude.toFixed(3)}` : '—' },
  ];

  const speciesCols = [
    { key: 'common_name', label: 'Common Name', render: r => <span style={{ fontWeight: 600 }}>{r.common_name}</span> },
    { key: 'scientific_name', label: 'Scientific Name', render: r => <span style={{ fontStyle: 'italic', color: color.textMuted }}>{r.scientific_name}</span> },
    { key: 'family', label: 'Family', render: r => r.family || '—' },
    { key: 'category', label: 'Category', render: r => (
      <Badge tone={r.category === 'pelagic' ? 'info' : r.category === 'demersal' ? 'success' : 'warning'}>{r.category}</Badge>
    ) },
    { key: 'iucn_status', label: 'IUCN Status', render: r => r.iucn_status || '—' },
    { key: 'verification_status', label: 'Verification', render: r => <span style={{ fontSize: 12, color: color.textMuted }}>{r.verification_status}</span> },
  ];

  return (
    <Layout title="Intelligence" subtitle="Geography & species data — Western Indian Ocean coastal zones">
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: space(5), flexWrap: 'wrap', gap: space(3) }}>
        <Tabs options={TABS} value={tab} onChange={setTab} />
        <select value={country} onChange={e => setCountry(e.target.value)} style={{ ...inputStyle, width: 'auto', padding: '7px 12px' }}>
          {countries.map(c => <option key={c} value={c}>{COUNTRY_NAMES[c] || c}</option>)}
        </select>
      </div>

      {tab === 'Overview' && quality && (
        <div style={{ display: 'flex', gap: space(4), flexWrap: 'wrap', marginBottom: space(5) }}>
          <StatCard label="Landing Sites" value={quality.total_landing_sites} icon={MapPin} />
          <StatCard label="BMUs" value={quality.total_bmus} icon={Navigation} />
          <StatCard label="Species Catalogued" value={quality.total_species} icon={Fish} tone="success" />
          <StatCard label="Sources" value={quality.total_sources} icon={Database} />
          <StatCard label="% Verified" value={`${quality.pct_verified}%`} icon={CheckCircle2} tone="success" />
          <StatCard label="% With Coordinates" value={`${quality.pct_with_coordinates}%`} icon={MapPin} />
          <StatCard label="Needs Verification" value={quality.needs_verification_count} icon={AlertTriangle} tone={quality.needs_verification_count > 0 ? 'danger' : 'default'} />
          <StatCard label="Unreconciled Claims" value={quality.unreconciled_claims_count} icon={FileWarning} tone={quality.unreconciled_claims_count > 0 ? 'danger' : 'default'} />
        </div>
      )}

      {loading ? (
        <div style={{ textAlign: 'center', padding: 40, color: color.textMuted }}>Loading {country} intelligence...</div>
      ) : (
        <>
          {tab === 'Geography' && (
            <Card>
              <div style={{ fontFamily: font.display, fontWeight: 700, fontSize: 15, color: color.ink, marginBottom: space(3), display: 'flex', alignItems: 'center', gap: 8 }}>
                <Layers size={16} color={color.primary} /> Administrative Geography Tree
              </div>
              {tree.length === 0 ? (
                <div style={{ color: color.textFaint }}>No geography data for this country.</div>
              ) : tree.map(n => <TreeNode key={n.id} node={n} />)}
            </Card>
          )}

          {tab === 'Landing Sites' && (
            <Card padded={false}>
              <DataTable columns={siteCols} rows={sites} rowKey={r => r.id} emptyMessage="No landing sites found." />
            </Card>
          )}

          {tab === 'Species' && (
            <Card padded={false}>
              <DataTable columns={speciesCols} rows={species} rowKey={r => r.id} emptyMessage="No species catalogued." />
            </Card>
          )}
        </>
      )}
    </Layout>
  );
}
