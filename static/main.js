document.addEventListener('DOMContentLoaded', () => {
  setupVideoSearch();
  setupVideoModal();
  setupPageLoader();
  setupVoiceSearch();
  setupStatsCharts();
});

function setupPageLoader() {
  const loader = document.getElementById('page-loader');
  if (!loader) return;
  window.addEventListener('beforeunload', () => {
    loader.classList.remove('hidden');
  });
}

function setupVideoSearch() {
  const searchForm = document.getElementById('video-search-form');
  const searchInput = document.getElementById('video-search-input');
  const results = document.getElementById('video-results');
  const recommended = document.getElementById('recommended-videos');
  const loader = document.getElementById('video-search-loader');
  const categoryButtons = document.querySelectorAll('.category-btn');
  const voiceButton = document.getElementById('video-search-voice');
  let activeCategory = 'Fitness';

  if (!searchForm || !results || !recommended) return;

  const sampleRecommended = [
    { id: 'dQw4w9WgXcQ', title: 'Easy Morning Yoga for Beginners', channel: 'Health Flow', duration: '8:12', thumbnail: 'https://i.ytimg.com/vi/dQw4w9WgXcQ/hqdefault.jpg' },
    { id: '3GwjfUFyY6M', title: '5-Minute Desk Stretches', channel: 'Wellness Lab', duration: '5:02', thumbnail: 'https://i.ytimg.com/vi/3GwjfUFyY6M/hqdefault.jpg' },
    { id: 'M7lc1UVf-VE', title: 'Nutrition Tips for a Healthy Day', channel: 'Nutrition Studio', duration: '7:45', thumbnail: 'https://i.ytimg.com/vi/M7lc1UVf-VE/hqdefault.jpg' },
  ];

  populateVideoCards(recommended, sampleRecommended);

  const fetchVideos = async (query, category) => {
    loader.classList.remove('hidden');
    results.innerHTML = '';
    try {
      const params = new URLSearchParams({ q: query, category });
      const response = await fetch(`/videos/search?${params.toString()}`);
      const data = await response.json();
      const items = data.videos || [];
      if (items.length === 0) {
        results.innerHTML = '<div class="empty-state">No videos found. Try another search term.</div>';
      } else {
        populateVideoCards(results, items);
      }
    } catch (err) {
      results.innerHTML = '<div class="empty-state">Unable to fetch videos right now.</div>';
    } finally {
      loader.classList.add('hidden');
    }
  };

  categoryButtons.forEach((button) => {
    button.addEventListener('click', () => {
      categoryButtons.forEach((node) => node.classList.remove('active'));
      button.classList.add('active');
      activeCategory = button.dataset.category;
      if (searchInput.value.trim()) {
        fetchVideos(searchInput.value.trim(), activeCategory);
      }
    });
  });

  searchForm.addEventListener('submit', (event) => {
    event.preventDefault();
    const query = searchInput.value.trim();
    if (!query) return;
    fetchVideos(query, activeCategory);
  });

  if (voiceButton && 'SpeechRecognition' in window || 'webkitSpeechRecognition' in window) {
    const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
    const recognition = new SpeechRecognition();
    recognition.lang = 'en-US';
    recognition.interimResults = false;
    recognition.addEventListener('result', (event) => {
      const transcript = event.results[0][0].transcript;
      if (transcript) {
        searchInput.value = transcript;
        fetchVideos(transcript, activeCategory);
      }
    });
    voiceButton.addEventListener('click', () => recognition.start());
  } else if (voiceButton) {
    voiceButton.addEventListener('click', () => {
      alert('Voice search is not supported in this browser.');
    });
  }
}

function populateVideoCards(container, videos) {
  container.innerHTML = videos
    .map((video) => {
      return `
        <article class="video-card">
          <div class="video-thumb" style="background-image:url('${video.thumbnail}')"></div>
          <div class="video-card-body">
            <span class="video-duration">${video.duration}</span>
            <h3>${video.title}</h3>
            <p>${video.channel}</p>
            <button class="button button-secondary watch-btn" data-video-id="${video.id}" data-video-title="${video.title}">Watch</button>
          </div>
        </article>
      `;
    })
    .join('');
  container.querySelectorAll('.watch-btn').forEach((button) => {
    button.addEventListener('click', () => {
      const videoId = button.dataset.videoId;
      const title = button.dataset.videoTitle;
      openVideoModal(videoId, title);
    });
  });
}

function setupVideoModal() {
  const modal = document.getElementById('video-modal');
  const closeButton = document.getElementById('video-modal-close');
  const player = document.getElementById('video-player');
  const title = document.getElementById('video-modal-title');

  if (!modal || !player || !closeButton) return;

  closeButton.addEventListener('click', closeVideoModal);
  modal.addEventListener('click', (event) => {
    if (event.target === modal) closeVideoModal();
  });

  window.openVideoModal = (videoId, videoTitle) => {
    title.textContent = videoTitle;
    player.src = `https://www.youtube.com/embed/${videoId}?autoplay=1&rel=0`;
    modal.classList.remove('hidden');
    document.body.classList.add('modal-open');
  };

  function closeVideoModal() {
    player.src = '';
    modal.classList.add('hidden');
    document.body.classList.remove('modal-open');
  }
}

function setupStatsCharts() {
  const weightCanvas = document.getElementById('chart-weight');
  const sleepCanvas = document.getElementById('chart-sleep');
  const hydrationCanvas = document.getElementById('chart-hydration');

  if (weightCanvas) {
    new Chart(weightCanvas, {
      type: 'line',
      data: {
        labels: ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'],
        datasets: [{ label: 'Weight (kg)', data: [72, 71.5, 71.2, 71.0, 70.8, 70.7, 70.4], borderColor: '#4f46e5', backgroundColor: 'rgba(79,70,229,0.15)', tension: 0.3 }]
      },
      options: { responsive: true, plugins: { legend: { display: false } }, scales: { y: { beginAtZero: false } } }
    });
  }

  if (sleepCanvas) {
    new Chart(sleepCanvas, {
      type: 'bar',
      data: {
        labels: ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'],
        datasets: [{ label: 'Sleep quality', data: [75, 80, 78, 82, 74, 79, 84], backgroundColor: '#10b981' }]
      },
      options: { responsive: true, plugins: { legend: { display: false } }, scales: { y: { beginAtZero: true, max: 100 } } }
    });
  }

  if (hydrationCanvas) {
    new Chart(hydrationCanvas, {
      type: 'line',
      data: {
        labels: ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'],
        datasets: [
          { label: 'Water intake (L)', data: [1.6, 1.7, 1.8, 2.0, 1.9, 2.1, 2.2], borderColor: '#14b8a6', backgroundColor: 'rgba(20,184,166,0.15)', tension: 0.3 },
          { label: 'Calories burned', data: [320, 350, 340, 360, 330, 370, 380], borderColor: '#2563eb', backgroundColor: 'rgba(37,99,235,0.15)', tension: 0.3 }
        ]
      },
      options: { responsive: true, plugins: { legend: { position: 'top' } }, scales: { y: { beginAtZero: true } } }
    });
  }
}
