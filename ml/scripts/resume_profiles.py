"""
Source profiles for the synthetic resume-variant dataset.

Each profile is built ONLY from facts stated in a real resume supplied by the
project owner (originals live in ml/datasets/private/, which is git-ignored).

Privacy: names, e-mails, phone numbers and GitHub/LinkedIn handles are replaced
with placeholders. Project names, technologies and dates are kept because they
are what the analyzer needs to see.

No-fabrication rule: every bullet has two phrasings of the SAME fact:
  "s" = strong, ATS-friendly wording
  "w" = weak wording (passive, vague), used for the degraded variants
Neither phrasing adds metrics, tools or responsibilities missing from the source.
"tags" mark which target roles a bullet is relevant to (used for tailoring).
"""

PROFILES = {
    # Source: Aryan_Sharma_Resume.pdf
    "A": {
        "name": "Aarav Kapoor",
        "email": "aarav.kapoor@example.com",
        "phone": "+91 90000 00001",
        "links": ["github.com/example-a", "linkedin.com/in/example-a"],
        "location": "Noida, India",
        "headline": "B.Tech, Mathematics & Computing | Software Engineering & Applied AI",
        "summary_general": (
            "Mathematics and Computing undergraduate who builds end-to-end systems: secure "
            "networked applications in Java, data-driven backends in Python with FastAPI and "
            "PostgreSQL, and local AI tools that adapt to the hardware they run on."
        ),
        "summary_baseline": (
            "Mathematics and Computing undergraduate who builds end-to-end: secure networked systems in Java, "
            "data-driven backends in Python with FastAPI and PostgreSQL, and local AI tools that adapt to the "
            "hardware they run on."
        ),
        "targets": {
            "backend_engineer": {
                "title": "Backend Software Engineer",
                "tags": ["backend", "data", "java"],
                "summary": (
                    "Mathematics and Computing undergraduate focused on backend engineering: REST services "
                    "in Python with FastAPI and PostgreSQL, role-based dashboards, and reliable network "
                    "protocols in Java with retries and SHA-256 integrity checks."
                ),
            },
            "ml_engineer": {
                "title": "Machine Learning / Applied AI Engineer",
                "tags": ["ml", "data", "backend"],
                "summary": (
                    "Mathematics and Computing undergraduate building applied AI tools: an NLP and machine "
                    "learning resume analyzer, a hardware-aware local LLM assistant on Ollama, and Python "
                    "data work with NumPy, Pandas and scikit-learn."
                ),
            },
            "security_engineer": {
                "title": "Software Engineer, Security & Networking",
                "tags": ["security", "java", "backend"],
                "summary": (
                    "Mathematics and Computing undergraduate with hands-on applied cryptography: built a "
                    "cross-platform peer-to-peer transfer system in Java using AES-256-GCM, ECDH and SPAKE2 "
                    "pairing over TCP/UDP with SHA-256 integrity verification."
                ),
            },
        },
        "education": [
            {"school": "Jaypee Institute of Information Technology", "degree": "B.Tech, Mathematics and Computing",
             "dates": "2025 - 2029 (expected)", "location": "Noida", "detail": ""},
            {"school": "Paramount International School, Dwarka", "degree": "Class XII", "dates": "", "location": "", "detail": ""},
        ],
        "experience": [],
        "projects": [
            {"name": "Rooftop - Cross-Platform P2P File Sharing System",
             "tech": ["Java 22", "JavaScript", "HTML", "CSS", "TCP/UDP", "Cryptography"],
             "tags": ["security", "java", "backend"],
             "bullets": [
                 {"s": "Built a cross-platform file-sharing application for secure file and text transfer across Windows, macOS, Linux, Android and iOS over local networks.",
                  "w": "Made a file sharing app that works on different devices.", "tags": ["java", "backend", "security"]},
                 {"s": "Implemented end-to-end encryption with AES-256-GCM, ECDH and SPAKE2, with QR-based device pairing and PIN authentication.",
                  "w": "Worked on encryption and pairing for the app.", "tags": ["security"]},
                 {"s": "Developed resumable transfer protocols with automatic retries and SHA-256 integrity verification to guarantee data completeness.",
                  "w": "Was responsible for making transfers resume if they fail.", "tags": ["backend", "security", "java"]},
             ]},
            {"name": "OORVAR - Agricultural Supply-Chain Marketplace",
             "tech": ["Python", "FastAPI", "PostgreSQL"],
             "tags": ["backend", "data"],
             "bullets": [
                 {"s": "Co-developed a stubble-to-biomass marketplace connecting agricultural producers with biomass-consuming industries using Python, FastAPI and PostgreSQL.",
                  "w": "Helped with a marketplace website for farmers.", "tags": ["backend"]},
                 {"s": "Engineered a role-based dashboard for buyers to negotiate prices and integrated harvest predictions to automate stubble listings.",
                  "w": "Worked on a dashboard and some prediction stuff.", "tags": ["backend", "data", "ml"]},
             ]},
            {"name": "AI Resume Analyzer & ATS Optimizer",
             "tech": ["Python", "NLP", "Machine Learning", "React", "FastAPI", "LLMs"],
             "tags": ["ml", "backend", "data"],
             "bullets": [
                 {"s": "Built an AI-powered tool with NLP and machine learning that evaluates ATS compatibility, identifies skill gaps and gives actionable recommendations to improve resume quality and job relevance.",
                  "w": "Made a tool that checks resumes.", "tags": ["ml", "backend"]},
             ]},
            {"name": "Adapt AI - Hardware-Aware Local AI Assistant",
             "tech": ["Python", "Ollama", "Local AI"],
             "tags": ["ml"],
             "bullets": [
                 {"s": "Created a local AI assistant that profiles system RAM/VRAM to recommend and run the most suitable Ollama models.",
                  "w": "Worked on an AI assistant that runs locally.", "tags": ["ml"]},
                 {"s": "Built an interactive chat workspace supporting file attachments, contextual queries and isolated Python execution.",
                  "w": "Added a chat feature with file uploads.", "tags": ["ml", "backend"]},
             ]},
            {"name": "Vaayu - Airport Navigation & Assistance System",
             "tech": ["C", "C++", "Data Structures", "Algorithms"],
             "tags": ["backend"],
             "bullets": [
                 {"s": "Designed an algorithmic airport navigation system in C/C++ providing structured route guidance and passenger transit support.",
                  "w": "Did a project about airport navigation in C++.", "tags": ["backend"]},
             ]},
        ],
        "skills": {
            "Languages": ["C", "C++", "Python", "Java", "JavaScript", "HTML", "CSS"],
            "Frameworks & Libraries": ["FastAPI", "NumPy", "Pandas", "Matplotlib", "scikit-learn"],
            "Databases": ["PostgreSQL", "MySQL"],
            "Tools": ["Git", "GitHub", "VS Code", "Render", "Vercel"],
            "Design": ["Canva", "Figma", "Photoshop"],
        },
        "activities": [
            {"title": "Technical, Management & Digital Volunteer - AIML Hub, JIIT", "dates": "2026 - Present", "tags": ["leadership", "ml"],
             "s": "Co-organize technical events, workshops and community activities for the university's AI/ML student community and manage the hub's digital responsibilities.",
             "w": "Help out with events at the AI club."},
            {"title": "Technical Volunteer - DICE Hub, JIIT", "dates": "2026 - Present", "tags": ["leadership"],
             "s": "Support technical coordination and execution of workshops and events, driving student engagement.",
             "w": "Volunteer at events."},
        ],
        "achievements": [],
    },

    # Source: 2_1783851829.pdf
    "B": {
        "name": "Rohan Mehta",
        "email": "rohan.mehta@example.com",
        "phone": "+91 90000 00002",
        "links": ["github.com/example-b", "linkedin.com/in/example-b"],
        "location": "India",
        "headline": "Software Engineer",
        "summary_general": (
            "Computer Science undergraduate and frontend-focused software engineer with startup experience "
            "at a US fintech and an Indian Physical AI company, working across React, Next.js, client-side "
            "security testing and IoT data tooling."
        ),
        "summary_baseline": "",
        "targets": {
            "frontend_engineer": {
                "title": "Frontend Engineer",
                "tags": ["frontend", "fullstack", "design"],
                "summary": (
                    "Frontend engineer with startup experience building secure, performant web interfaces in "
                    "React and Next.js with TypeScript and Tailwind CSS, plus SEO/GEO optimization and a "
                    "design background in Figma."
                ),
            },
            "security_analyst": {
                "title": "Application Security Analyst",
                "tags": ["security", "frontend"],
                "summary": (
                    "Computer Science undergraduate with hands-on client-side security work at a fintech "
                    "startup: anti-tampering techniques and frontend security testing, using OWASP guidance, "
                    "Burp Suite and Wireshark."
                ),
            },
            "fullstack_developer": {
                "title": "Full-Stack Developer",
                "tags": ["fullstack", "backend", "frontend", "devops"],
                "summary": (
                    "Full-stack developer working across React/Next.js frontends, Node.js, Express and FastAPI "
                    "backends, MongoDB and MySQL, with Docker, GitHub Actions and Nginx deployments."
                ),
            },
        },
        "education": [
            {"school": "Jaypee Institute of Information Technology", "degree": "B.Tech, Computer Science",
             "dates": "2024 - 2028 (ongoing)", "location": "", "detail": ""},
            {"school": "Senior Secondary School", "degree": "Class XII", "dates": "2008 - 2023", "location": "",
             "detail": "", "baseline_detail": "I am sorry can't reveal the name. My worst experiences of life."},
        ],
        "experience": [
            {"title": "Junior Developer / Designer", "org": "Rootpay (US-based fintech startup)", "dates": "2026",
             "tags": ["frontend", "security", "fullstack"],
             "bullets": [
                 {"s": "Built secure, performant and user-friendly web experiences as a Frontend Engineer using React and Next.js.",
                  "w": "Worked on the frontend of the website.", "tags": ["frontend", "fullstack"]},
                 {"s": "Strengthened client-side security through anti-tampering techniques and frontend security testing.",
                  "w": "Was responsible for some security things on the frontend.", "tags": ["security", "frontend"]},
                 {"s": "Optimized the product's SEO and Generative Engine Optimization (GEO), improving discoverability across traditional search engines and AI-powered search platforms.",
                  "w": "Did SEO for the product.", "tags": ["frontend"]},
                 {"s": "Refined the user interface continuously for a seamless experience in a fast-paced startup environment.",
                  "w": "Made UI changes.", "tags": ["frontend", "design"]},
             ]},
            {"title": "Junior Developer", "org": "DataDensity (Physical AI startup)", "dates": "2026",
             "tags": ["frontend", "ml", "fullstack"],
             "bullets": [
                 {"s": "Developed data collection and visualization interfaces in Next.js for AI training pipelines combining IMU sensor data and camera footage.",
                  "w": "Worked on data collection screens.", "tags": ["frontend", "ml", "fullstack"]},
                 {"s": "Improved data workflows and supporting tools for efficient collection, processing and visualization of training data for robotics and computer vision.",
                  "w": "Helped with data workflows.", "tags": ["ml", "fullstack"]},
             ]},
            {"title": "Designing Freelancer", "org": "Self-employed", "dates": "2022 - 2024",
             "tags": ["design", "frontend"],
             "bullets": [
                 {"s": "Designed brand-consistent digital assets in Canva and Figma for clients across social media, business, education and marketing.",
                  "w": "Made designs for clients.", "tags": ["design"]},
                 {"s": "Collaborated directly with clients to translate requirements into modern designs while ensuring timely delivery.",
                  "w": "Talked to clients about what they wanted.", "tags": ["design"]},
             ]},
            {"title": "Technical Coordinator", "org": "AIML Hub, JIIT", "dates": "2026",
             "tags": ["leadership", "ml"],
             "bullets": [
                 {"s": "Lead technical initiatives for a community of 100+ AI and ML enthusiasts, organizing workshops, coding sessions and technical events.",
                  "w": "Part of the AI club team.", "tags": ["leadership", "ml"]},
             ]},
        ],
        "projects": [
            {"name": "KIWI - Git-inspired Version Control System", "tech": ["Java", "SHA-1", "CLI"],
             "tags": ["backend", "fullstack"],
             "bullets": [
                 {"s": "Built a version control system in Java with content-addressable object storage, staging, commits, branching and history tracking.",
                  "w": "Made a Git clone in Java.", "tags": ["backend"]},
             ]},
            {"name": "BudgetPe - AI Personal Finance Platform", "tech": ["JavaScript", "React", "Node.js", "MongoDB"],
             "tags": ["fullstack", "frontend", "ml"],
             "bullets": [
                 {"s": "Developed an AI-powered personal finance platform that analyzes transaction history, categorizes expenses and provides personalized budgeting insights.",
                  "w": "Made a budget app.", "tags": ["fullstack", "frontend", "ml"]},
             ]},
            {"name": "Naughty Pikachu - Real-time Chat", "tech": ["JavaScript", "WebSocket", "Node.js", "HTML", "CSS"],
             "tags": ["fullstack", "backend"],
             "bullets": [
                 {"s": "Built a lightweight real-time chat application with WebSockets and Node.js supporting instant messaging and temporary local message storage.",
                  "w": "Made a chat app.", "tags": ["fullstack", "backend"]},
             ]},
            {"name": "Jolly Joysticks - Cross-platform AI Desktop Client", "tech": ["Python", "PyQt", "AI APIs"],
             "tags": ["ml", "fullstack"],
             "bullets": [
                 {"s": "Developed a cross-platform Python/PyQt desktop client that integrates multiple AI models into one interface on Windows, Linux and macOS.",
                  "w": "Made a desktop app for AI.", "tags": ["ml"]},
             ]},
            {"name": "Laser Communication IoT", "tech": ["C++", "Arduino", "IoT", "Embedded Systems"],
             "tags": ["iot"],
             "bullets": [
                 {"s": "Built an IoT optical data-transmission system using laser modules and optical fibers with C++ on Arduino.",
                  "w": "Did a laser project with Arduino.", "tags": ["iot"]},
             ]},
            {"name": "Time Complexity Beauty", "tech": ["Python", "LaTeX", "Algorithms"],
             "tags": ["backend"],
             "bullets": [
                 {"s": "Benchmarked the Rabin-Karp algorithm across datasets of varying sizes to validate the Master Theorem and visualized empirical time complexity.",
                  "w": "Research project about time complexity.", "tags": ["backend"]},
             ]},
        ],
        "skills": {
            "Programming Languages": ["C++", "Python", "Java", "JavaScript", "TypeScript", "SQL"],
            "Frontend": ["React", "Next.js", "TypeScript", "HTML5", "CSS3", "Tailwind CSS"],
            "Backend": ["Node.js", "Express.js", "FastAPI", "REST APIs"],
            "Databases": ["MySQL", "MongoDB", "Firebase"],
            "Cybersecurity": ["OWASP", "Burp Suite", "Wireshark", "JWT", "OAuth", "Client-side Security Testing"],
            "DevOps & Tools": ["Docker", "Docker Compose", "GitHub Actions", "Nginx", "Linux", "Git"],
            "Cloud & Deployment": ["AWS", "Render", "Railway", "Vercel"],
            "Machine Learning": ["PyTorch", "OpenCV", "NumPy", "Pandas"],
            "Tools & Design": ["Figma", "Canva", "Postman", "VS Code", "Three.js"],
        },
        "activities": [],
        "achievements": [],
    },

    # Sources: 2_1782277995.pdf and 2_1782116522.pdf (two versions of one person's resume)
    "C": {
        "name": "Ishaan Bansal",
        "email": "ishaan.bansal@example.com",
        "phone": "+91 90000 00003",
        "links": ["linkedin.com/in/example-c"],
        "location": "Noida, Uttar Pradesh",
        "headline": "B.Tech Computer Science (CGPA 9.96/10)",
        "summary_general": (
            "Computer Science undergraduate (CGPA 9.96/10, JIIT) with project experience in machine "
            "learning, computer vision and full-stack development, and a JPMorgan Chase software "
            "engineering virtual experience building backend REST APIs."
        ),
        "summary_baseline": (
            "CS undergraduate (CGPA 9.96, JIIT) passionate about building developer communities and driving "
            "data-driven decision making. Active member of AI-TRONICS Club with hands-on project experience."
        ),
        "targets": {
            "ml_cv_engineer": {
                "title": "Machine Learning / Computer Vision Engineer",
                "tags": ["ml", "cv"],
                "summary": (
                    "Computer Science undergraduate (CGPA 9.96/10) building real-time computer vision with "
                    "Python, OpenCV and MediaPipe at 20-30 FPS, and a feature-driven diet recommendation "
                    "pipeline with engineered input features."
                ),
            },
            "backend_java_engineer": {
                "title": "Backend Software Engineer (Java)",
                "tags": ["backend", "java"],
                "summary": (
                    "Computer Science undergraduate (CGPA 9.96/10) who built backend REST APIs in Java with "
                    "Kafka and H2 in-memory databases during the JPMorgan Chase virtual experience, plus "
                    "RESTful backends with Firebase."
                ),
            },
            "android_developer": {
                "title": "Android Developer",
                "tags": ["android", "java", "backend"],
                "summary": (
                    "Computer Science undergraduate (CGPA 9.96/10) who shipped a production-ready Android UI "
                    "in Java with onboarding, profile setup and real-time updates, backed by REST APIs and "
                    "Firebase."
                ),
            },
        },
        "education": [
            {"school": "Jaypee Institute of Information Technology", "degree": "Bachelor of Technology in Computer Science",
             "dates": "Aug 2025 - Jun 2029", "location": "Uttar Pradesh, India", "detail": "CGPA 9.96/10.0"},
            {"school": "Gyanshree School", "degree": "XII, CBSE", "dates": "2024 - 2025", "location": "", "detail": "Grade 96.25%"},
            {"school": "Gyanshree School", "degree": "X, CBSE", "dates": "", "location": "", "detail": "Grade 97.4%"},
        ],
        "experience": [
            {"title": "Software Engineering Virtual Experience", "org": "JPMorgan Chase & Co. (Forage)", "dates": "May 2025 - Aug 2025",
             "tags": ["backend", "java"],
             "bullets": [
                 {"s": "Built backend REST APIs in Java in a simulated enterprise environment using event-driven concepts and Git-based workflows.",
                  "w": "Built some APIs in a virtual internship.", "tags": ["backend", "java"]},
                 {"s": "Implemented Kafka and an H2 in-memory database setup to build scalable backend REST APIs.",
                  "w": "Used Kafka and H2.", "tags": ["backend", "java"]},
                 {"s": "Developed and deployed a calorie-tracking application used by 100 users, built on a large food dataset with generated meals.",
                  "w": "Made an app that some people used to track calories.", "tags": ["backend", "android"]},
                 {"s": "Optimized application performance using in-memory databases.",
                  "w": "Made the app faster.", "tags": ["backend"]},
             ]},
            {"title": "Member", "org": "AI-TRONICS Club, JIIT", "dates": "2020 - 2025",
             "tags": ["leadership", "ml", "java"],
             "bullets": [
                 {"s": "Improved project completion rate by 30% through optimized project management.",
                  "w": "Helped projects get done.", "tags": ["leadership"]},
                 {"s": "Used Java and REST APIs with a client-server architecture and NoSQL databases for efficient data storage and retrieval.",
                  "w": "used Java and REST APIs.", "tags": ["java", "backend"]},
                 {"s": "Created an AR video effect for the Snapchat AR event.",
                  "w": "Participated in a Snapchat event.", "tags": ["cv"]},
             ]},
        ],
        "projects": [
            {"name": "VisionSense - Real-time Hand Gesture Recognition", "tech": ["Python", "OpenCV", "MediaPipe", "NumPy"],
             "tags": ["ml", "cv"],
             "bullets": [
                 {"s": "Developed a real-time hand gesture recognition system on webcam video streams with low-latency inference.",
                  "w": "Made a hand gesture project with a webcam.", "tags": ["ml", "cv"]},
                 {"s": "Implemented landmark-based feature extraction from hand keypoints to classify gestures such as open palm, fist, heart, thumbs up and thumbs down.",
                  "w": "Worked on detecting gestures.", "tags": ["ml", "cv"]},
                 {"s": "Optimized the inference pipeline to reach 20-30 FPS real-time performance on consumer hardware.",
                  "w": "Made it run in real time.", "tags": ["ml", "cv"]},
                 {"s": "Built an extensible gesture framework with confidence scoring and visual overlays for interpretability.",
                  "w": "Added overlays.", "tags": ["ml", "cv"]},
             ]},
            {"name": "NutriGenAI - Personalized Diet Planning", "tech": ["Android (Java)", "Python (ML)", "REST APIs", "Firebase"],
             "tags": ["android", "ml", "backend", "java"],
             "bullets": [
                 {"s": "Built an end-to-end diet planning system that generates meal recommendations from user goals, BMI, dietary preferences and health constraints.",
                  "w": "Made a diet app.", "tags": ["ml", "android"]},
                 {"s": "Designed a feature-driven recommendation pipeline combining domain rules with data-driven scoring.",
                  "w": "Worked on recommendations.", "tags": ["ml"]},
                 {"s": "Developed RESTful backend APIs for user profiles, diet generation and persistent storage.",
                  "w": "Made the backend.", "tags": ["backend", "java"]},
                 {"s": "Built a production-ready Android UI with onboarding, profile setup and real-time diet updates.",
                  "w": "Made the Android screens.", "tags": ["android"]},
             ]},
        ],
        "skills": {
            "Languages": ["Java", "Python", "C++", "C", "JavaScript", "HTML/CSS"],
            "Frameworks & Libraries": ["React", "Node.js", "Express", "OpenCV", "MediaPipe"],
            "Databases": ["MongoDB", "MySQL", "Firebase"],
            "Tools": ["Git", "Android Studio"],
            "Concepts": ["Object-Oriented Programming", "Data Structures & Algorithms", "REST APIs"],
        },
        "activities": [],
        "achievements": [
            {"s": "Merit-Based Haldiram Scholarship: full tuition fee waiver for academic excellence.", "w": "Got a scholarship."},
            {"s": "Solved 300+ Data Structures & Algorithms problems across arrays, hashing, binary search, recursion, linked lists, trees and graphs.",
             "w": "Did DSA problems."},
        ],
    },
}
