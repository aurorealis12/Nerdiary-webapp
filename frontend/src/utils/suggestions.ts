import type { WorkSuggestion } from '@/api/works'

// Why a work is suggested, in Polish, from the reason the backend computed.
export const suggestionReason = (item: WorkSuggestion): string => {
  switch (item.reason) {
    case 'similar':
      return item.because ? `Bo podobało Ci się „${item.because.title}”` : 'Podobne do Twoich ulubionych'
    case 'people':
      return item.people === 1
        ? 'Podobało się osobie o podobnym guście'
        : `Podobało się ${item.people} osobom o podobnym guście`
    case 'also_liked':
      return item.people === 1
        ? 'Lubi to też osoba, której podobało się to dzieło'
        : `Lubi to też ${item.people} osób, którym podobało się to dzieło`
    case 'popular':
      return 'Popularne w Nerdiary'
    default:
      return 'Nowe w katalogu'
  }
}

// On a work page the "because" is the page's own work: say it plainly.
export const workPageReason = (item: WorkSuggestion): string =>
  item.reason === 'similar' ? 'Podobne do tego dzieła' : suggestionReason(item)
