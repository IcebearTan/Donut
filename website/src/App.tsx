import { useEffect, useState } from 'react'
import { siteApi, type MobileReleaseInfo } from './lib/api'
import { useSiteTheme } from './lib/theme'
import { ArchitectureSection } from './components/ArchitectureSection'
import { BentoFeaturesSection } from './components/BentoFeaturesSection'
import { BetaApplyModal, type BetaModalMode, type PlatformPref } from './components/BetaApplyModal'
import { DownloadSection } from './components/DownloadSection'
import { FaqSection } from './components/FaqSection'
import { FooterSection } from './components/FooterSection'
import { HeroSection } from './components/HeroSection'
import { ProductShowcaseSection } from './components/ProductShowcaseSection'
import { SiteNavbar } from './components/SiteNavbar'

export function App() {
  const { themePreference, resolvedTheme, setTheme } = useSiteTheme()
  const [release, setRelease] = useState<MobileReleaseInfo | null>(null)
  const [loadingRelease, setLoadingRelease] = useState(true)
  const [modalState, setModalState] = useState<{
    open: boolean
    mode: BetaModalMode
    platform: PlatformPref
  }>({ open: false, mode: 'apply', platform: 'web' })

  useEffect(() => {
    let active = true
    siteApi
      .getLatestMobileRelease()
      .then((info) => {
        if (active) setRelease(info)
      })
      .catch(() => {
        if (active) setRelease(null)
      })
      .finally(() => {
        if (active) setLoadingRelease(false)
      })
    return () => {
      active = false
    }
  }, [])

  function openApply(platform: PlatformPref = 'web') {
    setModalState({ open: true, mode: 'apply', platform })
  }

  function openStatus() {
    setModalState({ open: true, mode: 'status', platform: 'web' })
  }

  return (
    <div className="min-h-screen flex flex-col" style={{ background: 'var(--bg-page)', color: 'var(--text-primary)' }}>
      <SiteNavbar
        themePreference={themePreference}
        resolvedTheme={resolvedTheme}
        onSetTheme={setTheme}
        onOpenApply={() => openApply('web')}
      />

      <main className="flex-1">
        <HeroSection release={release} onOpenApply={() => openApply('web')} />
        <ProductShowcaseSection />
        <BentoFeaturesSection />
        <DownloadSection
          release={release}
          loadingRelease={loadingRelease}
          onReserveDesktop={() => openApply('desktop')}
        />
        <ArchitectureSection />
        <FaqSection />
        <FooterSection
          release={release}
          onOpenApply={() => openApply('web')}
          onOpenStatus={openStatus}
        />
      </main>

      <BetaApplyModal
        open={modalState.open}
        initialMode={modalState.mode}
        initialPlatform={modalState.platform}
        onClose={() => setModalState((prev) => ({ ...prev, open: false }))}
      />
    </div>
  )
}
