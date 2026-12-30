const central = new Intl.DateTimeFormat('en-US', {timeZone: 'America/Chicago', weekday: 'short',
  month: 'short', day: 'numeric', year: 'numeric', hour: 'numeric', minute: '2-digit', timeZoneName: 'short'});

export const categories = {Minimal: '#dce7ee', Low: '#81c5dd', Moderate: '#ffcc66',
  High: '#a8263d', Unknown: '#b6b0c8'};

export const formatTime = iso => central.format(new Date(iso));
export const isStale = (publication, now) => now - Date.parse(publication.generated_at) >
    3600000 * publication.stale_after_hours;

// Keep both date and zone at boundaries, including the repeated fall-back hour.
export const formatInterval = (start, end) => start === end ? formatTime(end)
  : formatTime(start) + ' – ' + formatTime(end);
