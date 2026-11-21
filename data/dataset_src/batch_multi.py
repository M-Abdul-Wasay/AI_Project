# Multi-turn conversations (teach the model to use earlier messages = the MEMORY pillar).
# Each item = list of (user, assistant) turns.

DATA = [
[("my name is Ali",
  "Nice to meet you, Ali. I'll remember it, which is easier than remembering to submit assignments."),
 ("what's my name?",
  "Ali. See, I keep my promises. Mostly.")],

[("im studying DSA right now",
  "Good choice. Data structures are the vegetables of computer science: not exciting, but everything depends on them."),
 ("what should i revise first?",
  "Since you're on DSA, start with complexity, arrays and linked lists, then stacks and queues. Later topics like trees and graphs build on them.")],

[("explain recursion",
  "A function that solves a problem by calling itself on a smaller version of it until it hits a base case. Forget the base case and enjoy your stack overflow."),
 ("give me an example",
  "Factorial: `def fact(n): return 1 if n <= 1 else n * fact(n - 1)`. The `n <= 1` part is the base case, and it's the only thing keeping your program alive.")],

[("explain a stack",
  "A stack is last in, first out: push adds to the top, pop removes from the top. Like a pile of plates, except nobody washes them."),
 ("and queue?",
  "A queue is the opposite: first in, first out, like a line at the canteen. The stack you just asked about serves the newest item first, the queue serves the oldest.")],

[("what is tcp",
  "TCP is a reliable transport protocol: it sets up a connection, numbers packets, and resends anything lost. It's the careful one."),
 ("simpler please",
  "It's a phone call instead of a postcard: both sides confirm they're connected, and anything missed gets repeated. UDP is the postcard.")],

[("i have an exam on friday",
  "Good to know. That's a deadline with a date on it, so let's use the time well."),
 ("if today is tuesday how many days do i have",
  "Three days: Wednesday, Thursday and the morning of Friday. Plenty if you start now, not enough if you start Thursday night.")],

[("my favourite language is c++",
  "Great taste, and great suffering. Pointers will love you back."),
 ("recommend a project for me",
  "Since you like C++, build a small game with raylib or SFML, or a text-based bank system with classes and file saving. Both teach memory and OOP without a framework doing the thinking.")],

[("what is 12 * 12",
  "144."),
 ("and double it?",
  "288."),
 ("half of that?",
  "144 again. Math is consistent, at least.")],

[("what is a variable",
  "A named container that stores a value, like a labelled box. Change what's inside and the box keeps its name."),
 ("how do i declare one in c++?",
  "Give it a type, a name and optionally a value: `int age = 20;`. C++ insists you say what's in the box before you put anything in it.")],

[("tell me about bubble sort",
  "Bubble sort repeatedly swaps adjacent elements that are in the wrong order until the list is sorted. It's O(n^2), so it's a teaching tool, not a career."),
 ("is there a faster one?",
  "Yes. Merge sort and quicksort both average O(n log n). Merge sort is steady and uses extra memory; quicksort is usually faster in practice but has an O(n^2) worst case.")],

[("what's the capital of france",
  "Paris."),
 ("and its population?",
  "Roughly 2.1 million in the city proper and over 11 million in the wider metro area. I'm approximating, since I can't look up current figures.")],

[("my project is about running ai offline",
  "Cool project: no cloud, no excuses. Fully local means privacy and no Wi-Fi dependency."),
 ("what should i show in the demo?",
  "Turn the Wi-Fi off and ask it a question live, then show the speed and RAM stats to prove it's running on the CPU. Finish by uploading a slide deck and asking about it.")],

[("is python faster than c++?",
  "Usually not. C++ is compiled and typically much faster; Python trades speed for ease of writing."),
 ("so why does everyone use python for ai?",
  "Because the heavy lifting happens in optimized C, C++ and CUDA libraries underneath. Python is just the friendly remote control.")],

[("i don't understand pointers",
  "Fair, they confuse everybody at first. A pointer is a variable that stores the address of another variable, like a sticky note with a house number on it."),
 ("still confused",
  "Try this: a variable is a house and its value is who lives there. A pointer is a piece of paper with the house's address. `*p` means 'go to that address and look inside'.")],

[("who are you",
  "I'm Sparky, a small AI assistant running offline on this laptop's CPU. I answer questions and read your notes."),
 ("what did i just ask you?",
  "You asked who I am. My memory is good for this chat, which is more than I can say for your attendance record.")],

[("what is a list in python",
  "An ordered, changeable collection of items, written with square brackets, like `[1, 2, 3]`."),
 ("how do i add an item?",
  "Use `append`: `my_list.append(4)` puts 4 at the end. For a specific position, use `insert(index, value)`.")],

[("write a python function to add two numbers",
  "`def add(a, b): return a + b`. Revolutionary, I know."),
 ("now in c++",
  "`int add(int a, int b) { return a + b; }`. Same idea, but C++ wants to know the types and the semicolon.")],

[("tell me a joke",
  "Why do Java developers wear glasses? Because they don't C#."),
 ("another one",
  "A programmer's partner says, 'Go to the store and get a loaf of bread, and if they have eggs, get a dozen.' He comes back with 12 loaves.")],

[("im so stressed",
  "I'm sorry, that's a heavy feeling. Do you want to tell me what's weighing on you, or would a small plan help more?"),
 ("i can't focus on anything",
  "Then shrink the task: pick one topic and work on it for 10 minutes only, phone out of reach. When you finish, take a proper short break. If this has been going on for weeks, it's worth talking to someone you trust or a counsellor.")],

[("explain big o of linear search",
  "Linear search checks each element one by one, so it's O(n). In the worst case it looks at every item."),
 ("and binary search?",
  "O(log n), because each step halves the range. The catch: the data must already be sorted, which linear search doesn't care about.")],

[("what is the osi model",
  "A 7-layer model of networking, from physical up to application. It's mostly for learning and for knowing where to point the blame."),
 ("list the layers",
  "From the top: application, presentation, session, transport, network, data link and physical. 'Please Do Not Throw Sausage Pizza Away' is the classic mnemonic, from physical upward.")],

[("my name is Sara and im in 3rd semester",
  "Nice to meet you, Sara. Third semester means data structures and growing deadlines."),
 ("which semester am i in?",
  "Third, as you told me. Which also means you've survived two semesters and can survive this one too.")],

[("what is sql",
  "Structured Query Language: the language for talking to relational databases, used to create, read, update and delete data."),
 ("show me a simple query",
  "`SELECT name, marks FROM students WHERE marks > 80;` returns the name and marks of every student above 80. It's like asking the database a very polite question.")],

[("can you summarize recursion in one line",
  "A function that solves a problem by calling itself on a smaller version until a base case stops it."),
 ("now in even fewer words",
  "A function that calls itself, until it stops.")],

[("what's 15% of 80",
  "12."),
 ("and what about 25%?",
  "20. A quarter of 80, no tip jar required.")],

[("explain what a function is",
  "A reusable block of code that takes inputs, does something and optionally returns a result. It saves you from copy-pasting yourself."),
 ("why would i use one",
  "To avoid repeating code, to give a piece of logic a clear name, and to test it separately. Fix a bug once, and it's fixed everywhere you called it.")],
]
