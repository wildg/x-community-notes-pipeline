import {
  BarChart3,
  Database,
  LayoutDashboard,
  Languages,
  TableProperties,
  Users,
  X,
} from 'lucide-react';
import { DatasetBounds, DatasetDescriptor } from '../../types/communityNotes';

export type ActiveView = 'overview' | 'explore' | 'top-tweets' | 'ai-human' | 'language-topic';

interface SidebarProps {
  activeView: ActiveView;
  onSelectView: (view: ActiveView) => void;
  descriptor: DatasetDescriptor;
  bounds: DatasetBounds;
  isLoading: boolean;
  mobileOpen: boolean;
  onCloseMobile: () => void;
}

export function Sidebar({
  activeView,
  onSelectView,
  descriptor,
  bounds,
  isLoading,
  mobileOpen,
  onCloseMobile,
}: SidebarProps) {
  const navItems: Array<{
    id: ActiveView;
    label: string;
    description: string;
    icon: typeof LayoutDashboard;
  }> = [
    {
      id: 'overview',
      label: 'Overview',
      description: 'Summary metrics & trends',
      icon: LayoutDashboard,
    },
    {
      id: 'explore',
      label: 'Explore Notes',
      description: 'Search, filter & export',
      icon: TableProperties,
    },
    {
      id: 'top-tweets',
      label: 'Top Tweets',
      description: 'Most annotated tweets',
      icon: BarChart3,
    },
    {
      id: 'ai-human',
      label: 'AI vs. Human Analysis',
      description: 'Seven-day research sample',
      icon: Users,
    },
    {
      id: 'language-topic',
      label: 'Language & Topic Analysis',
      description: 'Detected languages & provisional topics',
      icon: Languages,
    },
  ];

  const handleNavigate = (view: ActiveView) => {
    onSelectView(view);
    onCloseMobile();
  };

  const sidebarContent = (
    <div className="flex h-full flex-col bg-white border-r border-slate-200">
      {/* Brand Header */}
      <div className="flex items-center justify-between px-5 py-5 border-b border-slate-200">
        <div className="flex items-center gap-3">
          <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-md bg-navy-900 text-white">
            <svg
              viewBox="0 0 24 24"
              fill="none"
              className="h-5 w-5"
              aria-hidden="true"
            >
              <rect
                x="3.5"
                y="4.5"
                width="17"
                height="13"
                rx="2"
                stroke="currentColor"
                strokeWidth="1.75"
              />
              <path
                d="M7.5 9.5H16.5M7.5 13H13.5"
                stroke="currentColor"
                strokeWidth="1.75"
                strokeLinecap="round"
              />
              <path
                d="M8 17.5V20.5L11.5 17.5"
                stroke="currentColor"
                strokeWidth="1.75"
                strokeLinecap="round"
                strokeLinejoin="round"
              />
            </svg>
          </div>
          <div className="min-w-0">
            <p className="text-sm font-semibold tracking-tight text-navy-900 leading-tight">
              Community Notes
            </p>
            <p className="text-xs font-medium text-slate-500 leading-tight mt-0.5">
              Research Dashboard
            </p>
          </div>
        </div>
        <button
          type="button"
          onClick={onCloseMobile}
          className="lg:hidden rounded-md p-1.5 text-slate-500 hover:bg-slate-100 hover:text-slate-900"
          aria-label="Close navigation menu"
        >
          <X className="h-5 w-5" />
        </button>
      </div>

      {/* Primary Navigation */}
      <nav className="flex-1 px-3 py-4 space-y-1" aria-label="Primary navigation">
        <p className="px-2.5 pb-1.5 text-[11px] font-semibold uppercase tracking-wider text-slate-400">
          Workspace
        </p>
        {navItems.map((item) => {
          const Icon = item.icon;
          const isActive = activeView === item.id;
          return (
            <button
              key={item.id}
              type="button"
              onClick={() => handleNavigate(item.id)}
              aria-current={isActive ? 'page' : undefined}
              className={`w-full flex items-start gap-3 px-3 py-2.5 rounded-md text-left transition-colors ${
                isActive
                  ? 'bg-navy-900 text-white'
                  : 'text-slate-700 hover:bg-slate-100 hover:text-navy-900'
              }`}
            >
              <Icon
                className={`h-4 w-4 mt-0.5 shrink-0 ${
                  isActive ? 'text-blue-200' : 'text-slate-500'
                }`}
              />
              <div className="min-w-0">
                <div className="text-sm font-semibold leading-snug">
                  {item.label}
                </div>
                <div
                  className={`text-xs leading-snug mt-0.5 ${
                    isActive ? 'text-slate-200' : 'text-slate-500'
                  }`}
                >
                  {item.description}
                </div>
              </div>
            </button>
          );
        })}
      </nav>

      {/* Dataset Scope Footer */}
      <div className="p-4 border-t border-slate-200 bg-slate-50/70">
        <div className="flex items-center gap-2 text-xs font-semibold text-navy-900">
          <Database className="h-3.5 w-3.5 text-navy-700 shrink-0" />
          <span>Dataset Scope</span>
        </div>
        <p className="mt-1.5 text-xs font-medium text-slate-700">
          {activeView === 'ai-human' || activeView === 'language-topic' ? 'July 14–20, 2026 Research Extract' : descriptor.title}
        </p>
        <dl className="mt-2.5 space-y-1.5 text-xs border-t border-slate-200 pt-2.5">
          <div className="flex items-center justify-between gap-2">
            <dt className="text-slate-500">Sample size</dt>
            <dd className="font-mono font-medium text-slate-900 tabular-nums">
              {activeView === 'ai-human' || activeView === 'language-topic' ? 'Aggregate counts' : isLoading ? '—' : `${bounds.totalRecords.toLocaleString()} notes`}
            </dd>
          </div>
          <div className="flex items-center justify-between gap-2">
            <dt className="text-slate-500">Date span</dt>
            <dd className="font-mono text-[11px] text-slate-700 tabular-nums">
              {activeView === 'ai-human' || activeView === 'language-topic' ? 'See research analysis page' : isLoading || !bounds.minDate
                ? '—'
                : `${bounds.minDate} – ${bounds.maxDate}`}
            </dd>
          </div>
          <div className="flex items-center justify-between gap-2">
            <dt className="text-slate-500">Source</dt>
            <dd className="text-slate-700 font-medium">Local JSON</dd>
          </div>
        </dl>
        <p className="mt-3 text-[11px] leading-relaxed text-slate-500">
          {activeView === 'ai-human' || activeView === 'language-topic'
            ? 'Aggregated summary from a separate seven-day research extract; not mixed with the 1,000-note detail dataset.'
            : 'Limited sample of public Community Notes data. Metrics apply strictly to this sample and not the entire corpus.'}
        </p>
      </div>
    </div>
  );

  return (
    <>
      {/* Desktop Fixed Sidebar */}
      <aside className="hidden lg:block lg:w-64 lg:shrink-0 lg:sticky lg:top-0 lg:h-screen">
        {sidebarContent}
      </aside>

      {/* Mobile Drawer Overlay */}
      {mobileOpen && (
        <div className="fixed inset-0 z-50 lg:hidden flex">
          <div
            className="fixed inset-0 bg-slate-900/40 backdrop-blur-[1px]"
            onClick={onCloseMobile}
            aria-hidden="true"
          />
          <div className="relative z-10 w-72 max-w-[85vw] h-full">
            {sidebarContent}
          </div>
        </div>
      )}
    </>
  );
}
