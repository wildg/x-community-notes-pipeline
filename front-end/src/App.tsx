import { useState } from 'react';
import { Menu, RefreshCw } from 'lucide-react';
import { ExploreNotesPage } from './components/explore/ExploreNotesPage';
import { ActiveView, Sidebar } from './components/layout/Sidebar';
import { OverviewPage } from './components/overview/OverviewPage';
import { TopTweetsPage } from './components/top-tweets/TopTweetsPage';
import { AiHumanPage } from './components/ai-human/AiHumanPage';
import { LanguageTopicPage } from './components/language-topic/LanguageTopicPage';
import { useCommunityNotes } from './hooks/useCommunityNotes';

export default function App() {
  const [activeView, setActiveView] = useState<ActiveView>('overview');
  const [mobileMenuOpen, setMobileMenuOpen] = useState<boolean>(false);

  const {
    activeDescriptor,
    reload,
    isLoading,
    error,
    notes,
    bounds,
    filters,
    hasActiveFilters,
    granularity,
    setGranularity,
    sortConfig,
    toggleSort,
    sortedFilteredNotes,
    overviewMetrics,
    classificationBreakdown,
    timeSeries,
    updateStartDate,
    updateEndDate,
    updateClassification,
    toggleClassification,
    updateSearchQuery,
    resetFilters,
  } = useCommunityNotes();

  const viewTitle =
    activeView === 'overview'
      ? 'Overview Dashboard'
      : activeView === 'explore'
        ? 'Explore Notes'
        : activeView === 'top-tweets' ? 'Top Tweets'
        : activeView === 'ai-human' ? 'AI vs. Human Analysis' : 'Language & Topic Analysis';

  const viewSubtitle =
    activeView === 'overview'
      ? 'Creation volume, classification shares, and unique tweet coverage across the sample.'
      : activeView === 'explore'
        ? 'Search, filter, sort, inspect individual summaries, and export matching rows as CSV.'
        : activeView === 'top-tweets' ? 'Sample tweets ranked by Community Note count, with date-window filtering, note inspection, and CSV export.'
          : activeView === 'ai-human' ? 'Compare AI-labeled and Human-labeled Community Notes in the separate July 14–20 research extract.'
          : 'Explore detected languages and provisional topics in the July 14–20 research sample.';

  return (
    <div className="min-h-screen flex bg-slate-50 text-slate-900">
      <Sidebar
        activeView={activeView}
        onSelectView={setActiveView}
        descriptor={activeDescriptor}
        bounds={bounds}
        isLoading={isLoading}
        mobileOpen={mobileMenuOpen}
        onCloseMobile={() => setMobileMenuOpen(false)}
      />

      <div className="flex-1 flex flex-col min-w-0">
        {/* Top Workspace Header */}
        <header className="sticky top-0 z-30 border-b border-slate-200 bg-white/95 backdrop-blur-xs">
          <div className="mx-auto max-w-[1400px] px-4 sm:px-6 lg:px-8 h-16 flex items-center justify-between gap-4">
            <div className="flex items-center gap-3 min-w-0">
              <button
                type="button"
                onClick={() => setMobileMenuOpen(true)}
                className="lg:hidden rounded-md border border-slate-200 p-2 text-slate-700 hover:bg-slate-100"
                aria-label="Open navigation menu"
              >
                <Menu className="h-4 w-4" />
              </button>
              <div className="min-w-0">
                <div className="flex items-center gap-1.5 text-xs text-slate-500">
                  <span>Research Workspace</span>
                  <span>/</span>
                  <span className="font-medium text-navy-900 truncate">
                    {viewTitle}
                  </span>
                </div>
                <h1 className="text-base sm:text-lg font-bold tracking-tight text-navy-900 truncate">
                  {viewTitle}
                </h1>
              </div>
            </div>

            <div className="flex items-center gap-2 shrink-0">
              <div
                className="hidden sm:flex items-center rounded-md border border-slate-200 bg-slate-50 p-0.5"
                role="tablist"
                aria-label="View switcher"
              >
                <button
                  type="button"
                  role="tab"
                  aria-selected={activeView === 'overview'}
                  onClick={() => setActiveView('overview')}
                  className={`px-3 py-1.5 text-xs font-semibold rounded transition-colors whitespace-nowrap ${
                    activeView === 'overview'
                      ? 'bg-navy-900 text-white'
                      : 'text-slate-600 hover:text-navy-900'
                  }`}
                >
                  Overview
                </button>
                <button
                  type="button"
                  role="tab"
                  aria-selected={activeView === 'explore'}
                  onClick={() => setActiveView('explore')}
                  className={`px-3 py-1.5 text-xs font-semibold rounded transition-colors whitespace-nowrap ${
                    activeView === 'explore'
                      ? 'bg-navy-900 text-white'
                      : 'text-slate-600 hover:text-navy-900'
                  }`}
                >
                  Explore Notes
                </button>
                <button
                  type="button"
                  role="tab"
                  aria-selected={activeView === 'top-tweets'}
                  onClick={() => setActiveView('top-tweets')}
                  className={`px-3 py-1.5 text-xs font-semibold rounded transition-colors whitespace-nowrap ${
                    activeView === 'top-tweets'
                      ? 'bg-navy-900 text-white'
                      : 'text-slate-600 hover:text-navy-900'
                  }`}
                >
                  Top Tweets
                </button>
                <button
                  type="button"
                  role="tab"
                  aria-selected={activeView === 'ai-human'}
                  onClick={() => setActiveView('ai-human')}
                  className={`px-3 py-1.5 text-xs font-semibold rounded transition-colors whitespace-nowrap ${
                    activeView === 'ai-human' ? 'bg-navy-900 text-white' : 'text-slate-600 hover:text-navy-900'
                  }`}
                >
                  AI vs. Human
                </button>
                <button
                  type="button"
                  role="tab"
                  aria-selected={activeView === 'language-topic'}
                  onClick={() => setActiveView('language-topic')}
                  className={`px-3 py-1.5 text-xs font-semibold rounded transition-colors whitespace-nowrap ${
                    activeView === 'language-topic' ? 'bg-navy-900 text-white' : 'text-slate-600 hover:text-navy-900'
                  }`}
                >
                  Language & Topics
                </button>
              </div>
            </div>
          </div>
        </header>

        {/* Main Content Viewport */}
        <main className="flex-1 mx-auto w-full max-w-[1400px] px-4 sm:px-6 lg:px-8 py-6">
          <p className="mb-4 text-xs sm:text-sm text-slate-600">
            {viewSubtitle}
          </p>

          {activeView !== 'ai-human' && activeView !== 'language-topic' && error ? (
            <div
              role="alert"
              className="rounded-md border border-red-200 bg-white p-6 text-center max-w-lg mx-auto my-12"
            >
              <h2 className="text-base font-semibold text-slate-900">
                Unable to load sample dataset
              </h2>
              <p className="mt-1.5 text-xs text-slate-600">{error}</p>
              <button
                type="button"
                onClick={() => void reload()}
                className="mt-4 inline-flex items-center gap-1.5 rounded-md bg-navy-900 px-3.5 py-2 text-xs font-semibold text-white hover:bg-navy-800"
              >
                <RefreshCw className="h-3.5 w-3.5" />
                Retry Loading Data
              </button>
            </div>
          ) : activeView === 'ai-human' ? (
            <AiHumanPage />
          ) : activeView === 'language-topic' ? (
            <LanguageTopicPage />
          ) : activeView === 'overview' ? (
            <OverviewPage
              descriptor={activeDescriptor}
              bounds={bounds}
              filters={filters}
              hasActiveFilters={hasActiveFilters}
              isLoading={isLoading}
              metrics={overviewMetrics}
              timeSeries={timeSeries}
              granularity={granularity}
              classificationBreakdown={classificationBreakdown}
              onGranularityChange={setGranularity}
              onStartDateChange={updateStartDate}
              onEndDateChange={updateEndDate}
              onClassificationChange={updateClassification}
              onToggleClassification={toggleClassification}
              onResetFilters={resetFilters}
              onNavigateToExplore={() => setActiveView('explore')}
            />
          ) : activeView === 'explore' ? (
            <ExploreNotesPage
              descriptor={activeDescriptor}
              bounds={bounds}
              filters={filters}
              hasActiveFilters={hasActiveFilters}
              isLoading={isLoading}
              notes={sortedFilteredNotes}
              sortConfig={sortConfig}
              onToggleSort={toggleSort}
              onStartDateChange={updateStartDate}
              onEndDateChange={updateEndDate}
              onClassificationChange={updateClassification}
              onSearchChange={updateSearchQuery}
              onResetFilters={resetFilters}
            />
          ) : (
            <TopTweetsPage
              descriptor={activeDescriptor}
              bounds={bounds}
              notes={notes}
              isLoading={isLoading}
            />
          )}
        </main>
      </div>
    </div>
  );
}
