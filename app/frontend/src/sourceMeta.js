import {
  Activity,
  CalendarDays,
  CloudLightning,
  Database,
  Newspaper,
  PlaneTakeoff,
  Radiation,
  ShieldAlert,
  Siren,
  TrafficCone,
  Waves,
  Zap,
} from 'lucide-react'

export const SOURCE_META = {
  dwd: { Icon: CloudLightning, tone: 'blue', span: 'span-4', short: 'DWD' },
  nina: { Icon: Siren, tone: 'red', span: 'span-4', short: 'NINA' },
  autobahn: { Icon: TrafficCone, tone: 'amber', span: 'span-4', short: 'Autobahn' },
  smard: { Icon: Zap, tone: 'yellow', span: 'span-6', short: 'SMARD' },
  pegel: { Icon: Waves, tone: 'cyan', span: 'span-6', short: 'Pegel' },
  lebensmittelwarnung: { Icon: ShieldAlert, tone: 'green', span: 'span-4', short: 'BVL' },
  strahlenschutz: { Icon: Radiation, tone: 'lime', span: 'span-4', short: 'BfS' },
  travelwarning: { Icon: PlaneTakeoff, tone: 'sky', span: 'span-4', short: 'AA' },
  tagesschau: { Icon: Newspaper, tone: 'slate', span: 'span-6', short: 'Tagesschau' },
  feiertage: { Icon: CalendarDays, tone: 'violet', span: 'span-6', short: 'Kalender' },
}

export function sourceMeta(id) {
  return SOURCE_META[id] || { Icon: Database, tone: 'slate', span: 'span-4', short: id }
}

export const CATEGORY_ICONS = {
  warnungen: Siren,
  wetter: CloudLightning,
  verkehr: TrafficCone,
  energie: Zap,
  wasser: Waves,
  gesundheit: ShieldAlert,
  umwelt: Radiation,
  reisen: PlaneTakeoff,
  nachrichten: Newspaper,
  kalender: CalendarDays,
  gesellschaft: Activity,
  wirtschaft: Activity,
  verwaltung: Database,
  bildung: Database,
  geo: Database,
}
