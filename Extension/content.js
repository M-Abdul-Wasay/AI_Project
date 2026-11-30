
function getCourseName(doc, fallback = "Unknown Course") {
  return (
    doc.querySelector("h1")?.innerText.trim() ||
    doc.title ||
    fallback
  );
}

function getSectionName(link) {
  const section = link.closest(
    "li.section, .course-section"
  );

  if (!section) return "General";

  const heading = section.querySelector(
    ".sectionname, h3, h4"
  );

  return heading?.innerText.trim() || "General";
}

function extractResources(doc, pageUrl, courseName, courseId) {
  const links = [...doc.querySelectorAll("a[href]")];
  const resourceMap = new Map();

  links.forEach(link => {
    let url;

    try {
      url = new URL(link.getAttribute("href"), pageUrl);
    } catch {
      return;
    }

    if (
      url.hostname !== "lms.nust.edu.pk" ||
      url.pathname !== "/mod/resource/view.php"
    ) {
      return;
    }

    const resourceId = url.searchParams.get("id");
    if (!resourceId) return;

    const section = getSectionName(link);

    const name =
      link.innerText.trim() ||
      link.getAttribute("aria-label") ||
      link.getAttribute("title") ||
      `Resource ${resourceId}`;

    const resource = {
      name,
      url: url.href,
      course: courseName,
      courseId,
      section,
      resourceId
    };
    const existing = resourceMap.get(resourceId);

    if (!existing || (
      existing.section === "General" &&
      section !== "General"
    )) {
      resourceMap.set(resourceId, resource);
    }
  });

  return [...resourceMap.values()];
}

async function scanAllCourses() {
  const currentUrl = new URL(location.href);

  // If already inside a course, scan that course.
  if (currentUrl.pathname === "/course/view.php") {
    const courseName = getCourseName(document);

    return {
      courses: [courseName],
      resources: extractResources(
        document,
        location.href,
        courseName
      ),
      errors: []
    };
  }

  // Find course links on the dashboard.
  const courseMap = new Map();

  document.querySelectorAll(
    'a[href*="/course/view.php"]'
  ).forEach(link => {
    if (link.getClientRects().length === 0) return;
    try {
      const url = new URL(link.href);

      if (url.origin !== location.origin) return;

      const id = url.searchParams.get("id");
      if (!id) return;

      courseMap.set(id, {
        id,
        url: url.href,
        name: link.innerText.trim() || `Course ${id}`
      });

    } catch (error) {
      console.warn("Invalid course link:", error);
    }
  });

  const courses = [];
  const allResources = [];
  const errors = [];

  // Visit each course page using the logged-in session.
  for (const course of courseMap.values()) {
    try {
      const response = await fetch(course.url, {
        credentials: "include",
        redirect: "follow"
      });

      if (!response.ok) {
        throw new Error(`HTTP ${response.status}`);
      }

      if (
        new URL(response.url).pathname.includes("/login/")
      ) {
        throw new Error("Moodle login required");
      }

      const html = await response.text();

      const doc = new DOMParser().parseFromString(
        html,
        "text/html"
      );

      const courseName = getCourseName(
        doc,
        course.name
      );

      const resources = extractResources(
        doc,
        response.url,
        courseName
      );

      courses.push(courseName);
      allResources.push(...resources);

    } catch (error) {
      console.error(
        "Could not scan course:",
        course.name,
        error
      );

      errors.push({
        course: course.name,
        error: error.message
      });
    }
  }

  // Remove duplicate resource links.
  const uniqueResources = new Map();

  allResources.forEach(resource => {
    const key = `${resource.course}-${resource.resourceId}`;

    uniqueResources.set(key, resource);
  });

  return {
    courses,
    resources: [...uniqueResources.values()],
    errors
  };
}

chrome.runtime.onMessage.addListener(
  (message, sender, sendResponse) => {

    if (message.action === "SCAN_COURSES") {
      scanAllCourses()
        .then(sendResponse)
        .catch(error => {
          sendResponse({
            courses: [],
            resources: [],
            errors: [{ error: error.message }]
          });
        });

      return true;
    }

    if (message.action === "RESOLVE_RESOURCE") {
      (async () => {
        try {
          const response = await fetch(message.url, {
            credentials: "include",
            redirect: "follow"
          });

          if (!response.ok) {
            throw new Error(
              `Moodle returned HTTP ${response.status}`
            );
          }

          const finalUrl = response.url;
          const contentType =
            response.headers.get("content-type") || "";

          if (
            !contentType.includes("text/html") &&
            !finalUrl.includes("/mod/resource/view.php")
          ) {
            sendResponse({
              success: true,
              fileUrl: finalUrl,
              contentType
            });
            return;
          }

          const html = await response.text();

          const doc = new DOMParser().parseFromString(
            html,
            "text/html"
          );

          const fileLink = doc.querySelector(
            'a[href*="/pluginfile.php/"]'
          );

          const embeddedFile = doc.querySelector(
            'iframe[src*="/pluginfile.php/"], ' +
            'embed[src*="/pluginfile.php/"]'
          );

          const fileUrl =
            fileLink?.href || embeddedFile?.src;

          if (!fileUrl) {
            throw new Error(
              "Could not find the actual file URL."
            );
          }

          sendResponse({
            success: true,
            fileUrl,
            contentType: "resolved from Moodle page"
          });

        } catch (error) {
          console.error("Resource resolution failed:", error);

          sendResponse({
            success: false,
            error: error.message
          });
        }
      })();

      return true;
    }
  }
);
