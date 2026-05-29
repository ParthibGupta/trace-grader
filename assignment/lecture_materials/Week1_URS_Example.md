Week1_URS_Example

Example: User Requirements Specification of To-Do List App
## 1. Introduction
## 1.1 Purpose
The purpose of this document is to define the user requirements for the To-Do List App. The app
aims to provide a simple and intuitive way for users to manage their daily tasks effectively (i.e, the
what).
## 1.2 Scope
The To-Do List App will allow users to create, manage, and track tasks with due dates and reminders.
The app will be available as a web application and a mobile application for both Android and iOS.
## 1.3 Intended Audience
- End Users: Individuals who need to manage personal or work-related tasks.
- Developers: Responsible for implementing the requirements.
- Product Owners: Overseeing the product vision and roadmap.
1.4 Definitions and Acronyms
- Task: A unit of work a user needs to complete.
- Reminder: A notification alerting the user about a pending task.
- Category: A label for grouping tasks (e.g., Work, Personal, Shopping).
## 2. System Overview
The To-Do List App is a cross-platform application designed to help users manage their tasks
efficiently. The users can add tasks, set due dates, and receive reminders for upcoming deadlines.
The app allows tasks to be organized into categories for better management.
The interface will be designed to be simple and user-friendly, ensuring a seamless experience for
both new and experienced users. The system will provide basic offline functionality, syncing data
once an internet connection is available.
This app is intended for individual users who want a straightforward way to track their tasks without
unnecessary complexity.
## 3. Personas:
## Name: Emily Jenkins
## Role: The Busy Student
Background: Emily is a 19-year-old student in University of Sydney. She juggles multiple units and
their commitments daily, making it essential for her to have a structured way to manage tasks.
## Pain Points:
- Struggles to keep track of important deadlines.
- Needs an easy way to prioritize tasks without unnecessary features.

- Prefers a mobile-friendly app to access tasks on the go.
Goals and Needs:
- Wants a simple, no-frills task manager that helps her stay organized.
- Requires quick task entry and due date reminders.
- Prefers a clean UI that minimizes distractions.
## System Expectations:
- The app should allow quick task creation with minimal inputs.
- Notifications should be timely and non-intrusive, ensuring she stays on top of her deadlines.
- Tasks should be easily searchable and categorized for quick access.
- The system should work smoothly across both mobile and web platforms.
- Data should be automatically synced so she can switch between devices without losing
progress.
- The interface should be intuitive with no unnecessary complexity or clutter.
## 4. User Requirements
## 4.1 Task Management
- URS-01 The system shall allow users to create a new task by entering a title and optional
description.
- URS-02 The system shall allow users to edit an existing task.
- URS-03 The system shall allow users to delete tasks.
- URS-04 The system shall provide a checkbox to mark tasks as complete.
4.2 Due Dates and Reminders
- URS-05 The system shall allow users to set a due date for tasks.
- URS-06 The system shall provide notifications for tasks due within the next 24 hours.
- URS-07 The system shall notify users of overdue tasks.
## 4.3 Task Organization
- URS-08 The system shall allow users to create and assign tasks to categories.
- URS-09 The system shall allow users to filter and view tasks by category.
## 4.4 User Experience
- URS-10 The system shall have a clean and minimalistic user interface.
- URS-11 The system shall provide an undo option for deleted tasks.

## 5. User Stories
- As a user, I want to create a new task by entering a title and description so that I can keep
track of my tasks.
- As a user, I want to set due dates for tasks so that I am reminded before deadlines.
- As a user, I want to receive notifications for upcoming and overdue tasks so that I don’t miss
important deadlines.
- As a user, I want to categorize my tasks into different lists so that I can better organize them.
- As a user, I want to search for a specific task so that I can quickly find it without scrolling.
- As a user, I want an undo option for deleted tasks so that I can recover accidental deletions.
- As a user, I want a simple and clean UI so that I can focus on my tasks without distractions.
## 6. Use Cases
Use Case 1: Create a Task
## • Actor: User
- Description: The user creates a new task by entering a title and optional description.
- Preconditions: User has opened the app.
## • Main Flow:
o User taps on the “Add Task” button.
o User enters the task title and optional description.
o User saves the task.
o The task appears in the task list.
- Postconditions: The new task is saved and displayed in the task list.
Use Case 2: Set a Reminder for a Task
## • Actor: User
- Description: The user sets a due date and reminder for a task.
- Preconditions: The task exists in the system.
## • Main Flow:
o User selects a task.
o User sets a due date and selects a reminder option.
o User saves the changes.
o The system schedules the reminder.

- Postconditions: The task has an active reminder.
Use Case 3: Delete a Task
## • Actor: User
- Description: The user deletes a task from the list.
- Preconditions: The task exists in the system.
## • Main Flow:
o User selects a task.
o User taps the “Delete” button.
o The system prompts a confirmation.
o User confirms deletion.
o The task is removed from the list.
- Postconditions: The task is deleted permanently unless undo is available.
- Non-Functional Requirements
- Performance: The app shall load within 2 seconds on standard mobile devices.
- Usability: The app shall support English as the default language.
- Usability: The app shall support offline access with automatic sync when online.
- Security: User data shall be stored securely using end-to-end encryption.
- Scalability: The backend cloud should support simultaneous synchronization from at least
1000 devices.
## 8. Risks & Mitigation
- User adoption risk: Users may not find the app engaging enough.
o Mitigation: Conduct user research and iterative usability testing to refine the user
experience.
o Mitigation: Provide an intuitive onboarding experience to help new users get started
quickly.
- Data security risk: User data needs to be securely stored and protected.
o Mitigation: Implement end-to-end encryption for stored and transmitted data.
o Mitigation: Regularly update security protocols and conduct vulnerability
assessments.
- Scalability risk: Handling increased traffic and user growth.

o Mitigation: Use cloud-based infrastructure that can scale dynamically as user
demand grows.
o Mitigation: Optimize database queries and application performance to handle higher
loads efficiently.
- Assumptions and Constraints
- Users will have access to an internet connection for syncing tasks.
- The app will not include team collaboration or shared lists in the initial release.
- The app will be developed using a responsive design approach.
## 10. Acceptance Criteria
- Users must be able to create, edit, and delete tasks successfully.
- Task due dates and reminders must function correctly and send timely notifications.
- The app must allow users to categorize tasks and filter them accordingly.
- The app must provide a simple, intuitive interface with minimal learning curve.
- Synchronization between mobile and web platforms must function without data loss.
- The app must load within 2 seconds on standard mobile devices.
- Security measures, including encryption, must be in place to protect user data.
- The undo feature for deleted tasks must function correctly within a reasonable time frame.
## 11. Changelog
2025-02-04 -- Created by SimpleTasks Market Research
2025-02-10 -- Signed off by SimpleTasks Product Manager
