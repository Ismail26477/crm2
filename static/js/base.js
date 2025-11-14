// Navigation functionality
document.addEventListener("DOMContentLoaded", () => {
  initializeSidebar()
  initializeSearch()
  initializeAnimations()
  updateActiveNav()

  // Wait 500ms to ensure DOM is fully rendered
  setTimeout(() => {
    updateNavCounters()
    loadHomeStats()
    loadRecentActivities()  // Added call to load recent activities
  }, 500)
})

// Sidebar functionality
function initializeSidebar() {
  const sidebar = document.getElementById("sidebar")
  const sidebarToggle = document.getElementById("sidebarToggle")
  const mobileMenuBtn = document.getElementById("mobileMenuBtn")

  // Desktop sidebar toggle
  if (sidebarToggle) {
    sidebarToggle.addEventListener("click", () => {
      sidebar.classList.toggle("collapsed")
    })
  }

  // Mobile menu toggle
  if (mobileMenuBtn) {
    mobileMenuBtn.addEventListener("click", () => {
      sidebar.classList.toggle("open")
    })
  }

  // Close sidebar when clicking outside on mobile
  document.addEventListener("click", (event) => {
    if (window.innerWidth <= 768) {
      if (!sidebar.contains(event.target) && !mobileMenuBtn.contains(event.target)) {
        sidebar.classList.remove("open")
      }
    }
  })

  // Handle window resize
  window.addEventListener("resize", () => {
    if (window.innerWidth > 768) {
      sidebar.classList.remove("open")
    }
  })
}

// Update active navigation item based on current page
function updateActiveNav() {
  const currentPage = window.location.pathname.split("/").pop() || "index.html"
  const navItems = document.querySelectorAll(".nav-item")

  navItems.forEach((item) => {
    const href = item.getAttribute("href")
    if (href === currentPage) {
      item.classList.add("active")
    } else {
      item.classList.remove("active")
    }
  })
}

// Search functionality
function initializeSearch() {
  const searchInput = document.querySelector(".search-bar input")

  if (searchInput) {
    searchInput.addEventListener("input", (e) => {
      const query = e.target.value.toLowerCase()

      // Add debounce for better performance
      clearTimeout(searchInput.debounceTimer)
      searchInput.debounceTimer = setTimeout(() => {
        handleSearch(query)
      }, 300)
    })

    searchInput.addEventListener("keypress", (e) => {
      if (e.key === "Enter") {
        const query = e.target.value
        console.log("Searching for:", query)
        // Implement actual search functionality here
      }
    })
  }
}

function handleSearch(query) {
  if (query.length < 2) return

  console.log("Searching for:", query)
  // Implement search logic here
  // This could search through leads, deals, customers, etc.
}

// Animation on scroll
function initializeAnimations() {
  const observerOptions = {
    threshold: 0.1,
    rootMargin: "0px 0px -50px 0px",
  }

  const observer = new IntersectionObserver((entries) => {
    entries.forEach((entry) => {
      if (entry.isIntersecting) {
        entry.target.style.opacity = "1"
        entry.target.style.transform = "translateY(0)"
      }
    })
  }, observerOptions)

  // Observe elements that should animate
  const animatedElements = document.querySelectorAll(".access-card, .timeline-item")
  animatedElements.forEach((el) => {
    el.style.opacity = "0"
    el.style.transform = "translateY(20px)"
    el.style.transition = "opacity 0.5s ease, transform 0.5s ease"
    observer.observe(el)
  })
}

// Update notification badge
function updateNotificationBadge(count) {
  const badge = document.querySelector(".notification-dot")
  if (badge) {
    if (count > 0) {
      badge.style.display = "block"
    } else {
      badge.style.display = "none"
    }
  }
}

// Update nav counters
function updateNavCounters() {
  console.log("[v0] Starting updateNavCounters...")

  fetch("/api/sidebar-stats", {
    method: "GET",
    headers: {
      "Cache-Control": "no-cache, no-store, must-revalidate",
      Pragma: "no-cache",
    },
  })
    .then((response) => {
      console.log("[v0] API response status:", response.status)
      if (!response.ok) {
        throw new Error(`HTTP error! status: ${response.status}`)
      }
      return response.json()
    })
    .then((data) => {
      console.log("[v0] Full API response:", JSON.stringify(data))

      if (data.success && data.stats) {
        const stats = data.stats
        console.log("[v0] Stats data:", stats)

        const allCounts = document.querySelectorAll(".nav-count")
        console.log("[v0] Found", allCounts.length, "nav-count elements")

        if (allCounts.length >= 2) {
          // First nav-count is Leads
          allCounts[0].textContent = stats.total_leads
          console.log("[v0] Updated Leads to:", stats.total_leads)

          // Second nav-count is Pipeline
          allCounts[1].textContent = stats.pipeline_count
          console.log("[v0] Updated Pipeline to:", stats.pipeline_count)
        }

        if (allCounts.length >= 3) {
          allCounts[2].textContent = stats.total_customers
          console.log("[v0] Updated Customers to:", stats.total_customers)
        }

        const cardLeadsCount = document.getElementById("card-leads-count")
        if (cardLeadsCount) {
          cardLeadsCount.textContent = stats.total_leads
          console.log("[v0] Updated card leads badge to:", stats.total_leads)
        }

        const cardPipelineCount = document.getElementById("card-pipeline-count")
        if (cardPipelineCount) {
          cardPipelineCount.textContent = stats.pipeline_count
          console.log("[v0] Updated card pipeline badge to:", stats.pipeline_count)
        }
      } else {
        console.warn("[v0] Response success is false or no stats object")
      }
    })
    .catch((error) => {
      console.error("[v0] FETCH ERROR:", error)
    })

  // Refresh every 30 seconds
  setTimeout(() => {
    updateNavCounters()
  }, 30000)
}

// Load home page statistics
function loadHomeStats() {
  console.log("[v0] Starting loadHomeStats...")

  fetch("/api/home-stats", {
    method: "GET",
    headers: {
      "Cache-Control": "no-cache, no-store, must-revalidate",
      Pragma: "no-cache",
    },
    credentials: "same-origin",
  })
    .then((response) => {
      console.log("[v0] Home stats API response status:", response.status)
      if (!response.ok) {
        throw new Error(`HTTP error! status: ${response.status}`)
      }
      return response.json()
    })
    .then((data) => {
      console.log("[v0] Home stats data received:", JSON.stringify(data))

      if (data.success && data.stats) {
        const stats = data.stats
        console.log("[v0] Parsed stats:", stats)

        // Update Total Leads
        const totalLeadsElement = document.getElementById("totalLeadsValue")
        if (totalLeadsElement) {
          totalLeadsElement.textContent = stats.total_leads || "-"
          console.log("[v0] Updated Total Leads to:", stats.total_leads)
        } else {
          console.warn("[v0] totalLeadsValue element not found")
        }

        // Update Conversion Rate
        const conversionElement = document.getElementById("conversionRateValue")
        if (conversionElement) {
          conversionElement.textContent = (stats.conversion_rate || 0) + "%"
          console.log("[v0] Updated Conversion to:", stats.conversion_rate)
        } else {
          console.warn("[v0] conversionRateValue element not found")
        }

        // Update Active Deals
        const activeDealsElement = document.getElementById("activeDealsValue")
        if (activeDealsElement) {
          activeDealsElement.textContent = stats.active_deals || "-"
          console.log("[v0] Updated Active Deals to:", stats.active_deals)
        } else {
          console.warn("[v0] activeDealsValue element not found")
        }
      } else {
        console.warn("[v0] Response success is false or no stats object")
      }
    })
    .catch((error) => {
      console.error("[v0] HOME STATS FETCH ERROR:", error)
    })
}

// Load recent activities
function loadRecentActivities() {
  console.log("[v0] Starting loadRecentActivities...")

  fetch("/api/home-activities?limit=5", {
    method: "GET",
    headers: {
      "Cache-Control": "no-cache, no-store, must-revalidate",
      Pragma: "no-cache",
    },
    credentials: "same-origin",
  })
    .then((response) => {
      console.log("[v0] Activities API response status:", response.status)
      if (!response.ok) {
        throw new Error(`HTTP error! status: ${response.status}`)
      }
      return response.json()
    })
    .then((data) => {
      console.log("[v0] Activities data received:", JSON.stringify(data))

      if (data.success && data.activities) {
        const activitiesContainer = document.getElementById("activitiesContainer")
        if (!activitiesContainer) {
          console.warn("[v0] activitiesContainer element not found")
          return
        }

        // Clear existing content
        activitiesContainer.innerHTML = ""

        const activities = data.activities
        console.log("[v0] Processing", activities.length, "activities")

        if (activities.length === 0) {
          activitiesContainer.innerHTML = '<p style="text-align: center; color: var(--text-secondary);">No recent activities</p>'
          return
        }

        // Map activity types to icons and styles
        const activityConfig = {
          stage_change: {
            icon: "📋",
            label: "Stage Changed",
          },
          call: {
            icon: "📞",
            label: "Call Logged",
          },
          assigned: {
            icon: "👤",
            label: "Assigned",
          },
          lead_created: {
            icon: "👥",
            label: "Lead Added",
          },
          default: {
            icon: "📝",
            label: "Activity",
          },
        }

        activities.forEach((activity) => {
          const config = activityConfig[activity.activityType] || activityConfig.default
          const createdAt = new Date(activity.createdAt)
          const timeAgo = getTimeAgo(createdAt)

          const activityEl = document.createElement("div")
          activityEl.className = "activity-item"
          activityEl.innerHTML = `
            <div class="activity-icon">${config.icon}</div>
            <div class="activity-content">
              <div class="activity-description">${activity.description}</div>
              <div class="activity-meta">
                <span class="activity-actor">${activity.performedByName || "Unknown"}</span>
                <span class="activity-time">${timeAgo}</span>
              </div>
            </div>
          `
          activitiesContainer.appendChild(activityEl)
        })
      } else {
        const activitiesContainer = document.getElementById("activitiesContainer")
        if (activitiesContainer) {
          activitiesContainer.innerHTML = '<p style="color: var(--danger-color);">Error loading activities</p>'
        }
        console.warn("[v0] Response success is false or no activities array")
      }
    })
    .catch((error) => {
      console.error("[v0] ACTIVITIES FETCH ERROR:", error)
      const activitiesContainer = document.getElementById("activitiesContainer")
      if (activitiesContainer) {
        activitiesContainer.innerHTML = '<p style="color: var(--danger-color);">Error loading activities</p>'
      }
    })
}

// Helper function to calculate time ago (e.g., "5 minutes ago")
function getTimeAgo(date) {
  const seconds = Math.floor((new Date() - date) / 1000)
  let interval = seconds / 31536000

  if (interval > 1) {
    return Math.floor(interval) + " years ago"
  }
  interval = seconds / 2592000
  if (interval > 1) {
    return Math.floor(interval) + " months ago"
  }
  interval = seconds / 86400
  if (interval > 1) {
    return Math.floor(interval) + " days ago"
  }
  interval = seconds / 3600
  if (interval > 1) {
    return Math.floor(interval) + " hours ago"
  }
  interval = seconds / 60
  if (interval > 1) {
    return Math.floor(interval) + " minutes ago"
  }
  return Math.floor(seconds) + " seconds ago"
}

// User menu functionality
const userProfile = document.querySelector(".user-profile")
if (userProfile) {
  userProfile.addEventListener("click", () => {
    showUserMenu()
  })
}

function showUserMenu() {
  // Create a simple dropdown menu
  const existingMenu = document.querySelector(".user-dropdown")
  if (existingMenu) {
    existingMenu.remove()
    return
  }

  const menu = document.createElement("div")
  menu.className = "user-dropdown"
  menu.innerHTML = `
        <div class="dropdown-item" onclick="window.location.href='#'">
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                <path d="M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2"></path>
                <circle cx="12" cy="7" r="4"></circle>
            </svg>
            Profile
        </div>
        <div class="dropdown-item" onclick="window.location.href='#'">
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                <circle cx="12" cy="12" r="3"></circle>
                <path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 0 1 0 2.83 2 2 0 0 1-2.83 0l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 0 1-2 2 2 2 0 0 1-2-2v-.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 0 1 0-2.83 2 2 0 0 1 2.83 0l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 0 1-2-2 2 2 0 0 1-2 2v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 0 1 2.83 0 2 2 0 0 1 0 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 0 1 2 2 2 2 0 0 1-2 2h-.09a1.65 1.65 0 0 0-1.51 1z"></path>
            </svg>
            Settings
        </div>
        <div class="dropdown-divider"></div>
        <div class="dropdown-item danger" onclick="logout()">
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                <path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4"></path>
                <polyline points="16 17 21 12 16 7"></polyline>
                <line x1="21" y1="12" x2="9" y2="12"></line>
            </svg>
            Logout
        </div>
    `

  // Add styles for dropdown
  const style = document.createElement("style")
  style.textContent = `
        .user-dropdown {
            position: absolute;
            bottom: 80px;
            left: 1rem;
            right: 1rem;
            background: white;
            border-radius: 0.75rem;
            box-shadow: 0 10px 25px rgba(0, 0, 0, 0.15);
            padding: 0.5rem;
            z-index: 1000;
            animation: slideUp 0.2s ease;
        }
        .dropdown-item {
            display: flex;
            align-items: center;
            gap: 0.75rem;
            padding: 0.75rem;
            border-radius: 0.5rem;
            cursor: pointer;
            transition: all 0.2s;
            font-size: 0.938rem;
            color: var(--text-primary);
        }
        .dropdown-item:hover {
            background: var(--background);
        }
        .dropdown-item.danger {
            color: var(--danger-color);
        }
        .dropdown-divider {
            height: 1px;
            background: var(--border-color);
            margin: 0.5rem 0;
        }
    `
  document.head.appendChild(style)

  document.querySelector(".sidebar-footer").appendChild(menu)

  // Close menu when clicking outside
  setTimeout(() => {
    document.addEventListener("click", function closeMenu(e) {
      if (!menu.contains(e.target) && !userProfile.contains(e.target)) {
        menu.remove()
        document.removeEventListener("click", closeMenu)
      }
    })
  }, 0)
}

function logout() {
  if (confirm("Are you sure you want to logout?")) {
    console.log("Logging out...")
    // Implement logout logic here
    // Redirect to login page
    // window.location.href = 'login.html';
  }
}

// Toast notification system
function showToast(message, type = "info") {
  const toast = document.createElement("div")
  toast.className = `toast toast-${type}`

  const icons = {
    success:
      '<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M22 11.08V12a10 10 0 1 1-5.93-9.14"></path><polyline points="22 4 12 14.01 9 11.01"></polyline></svg>',
    error:
      '<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="10"></circle><line x1="15" y1="9" x2="9" y2="15"></line><line x1="9" y1="9" x2="15" y2="15"></line></svg>',
    warning:
      '<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M10.29 3.86L1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z"></path><line x1="12" y1="9" x2="12" y2="13"></line><line x1="12" y1="17" x2="12.01" y2="17"></line></svg>',
    info: '<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="10"></circle><line x1="12" y1="16" x2="12" y2="12"></line><line x1="12" y1="8" x2="12.01" y2="8"></line></svg>',
  }

  toast.innerHTML = `
        ${icons[type] || icons.info}
        <span>${message}</span>
        <button onclick="this.parentElement.remove()">
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                <line x1="18" y1="6" x2="6" y2="18"></line>
                <line x1="6" y1="6" x2="18" y2="18"></line>
            </svg>
        </button>
    `

  // Add toast styles if not already added
  if (!document.getElementById("toast-styles")) {
    const style = document.createElement("style")
    style.id = "toast-styles"
    style.textContent = `
            .toast {
                position: fixed;
                top: 100px;
                right: 2rem;
                background: white;
                padding: 1rem 1.5rem;
                border-radius: 0.75rem;
                box-shadow: 0 10px 25px rgba(0, 0, 0, 0.15);
                display: flex;
                align-items: center;
                gap: 0.75rem;
                z-index: 10000;
                animation: slideInRight 0.3s ease;
                max-width: 400px;
            }
            .toast button {
                background: transparent;
                border: none;
                cursor: pointer;
                color: var(--text-secondary);
                padding: 0.25rem;
                border-radius: 0.25rem;
                display: flex;
                transition: all 0.2s;
            }
            .toast button:hover {
                background: var(--background);
            }
            .toast-success {
                border-left: 4px solid var(--success-color);
                color: var(--success-color);
            }
            .toast-error {
                border-left: 4px solid var(--danger-color);
                color: var(--danger-color);
            }
            .toast-warning {
                border-left: 4px solid var(--warning-color);
                color: var(--warning-color);
            }
            .toast-info {
                border-left: 4px solid var(--primary-color);
                color: var(--primary-color);
            }
            .toast span {
                flex: 1;
                color: var(--text-primary);
                font-size: 0.938rem;
            }
            @keyframes slideInRight {
                from {
                    opacity: 0;
                    transform: translateX(100%);
                }
                to {
                    opacity: 1;
                    transform: translateX(0);
                }
            }
        `
    document.head.appendChild(style)
  }

  document.body.appendChild(toast)

  // Auto remove after 5 seconds
  setTimeout(() => {
    toast.style.animation = "slideInRight 0.3s ease reverse"
    setTimeout(() => toast.remove(), 300)
  }, 5000)
}

// Keyboard shortcuts
document.addEventListener("keydown", (e) => {
  // Ctrl/Cmd + K for search
  if ((e.ctrlKey || e.metaKey) && e.key === "k") {
    e.preventDefault()
    const searchInput = document.querySelector(".search-bar input")
    if (searchInput) {
      searchInput.focus()
    }
  }

  // Escape to close sidebar on mobile
  if (e.key === "Escape") {
    const sidebar = document.getElementById("sidebar")
    if (sidebar && sidebar.classList.contains("open")) {
      sidebar.classList.remove("open")
    }
  }
})

// Smooth scroll
document.querySelectorAll('a[href^="#"]').forEach((anchor) => {
  anchor.addEventListener("click", function (e) {
    e.preventDefault()
    const target = document.querySelector(this.getAttribute("href"))
    if (target) {
      target.scrollIntoView({
        behavior: "smooth",
        block: "start",
      })
    }
  })
})

window.refreshActivityFeed = function() {
  console.log("[v0] Refreshing activity feed and stats...")
  loadRecentActivities()
  loadHomeStats()
}

console.log("CRM Platform initialized successfully!")
