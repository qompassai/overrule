CREATE CONSTRAINT `overrule_component_id` FOR (n:`Component`) REQUIRE (n.`id`) IS UNIQUE;
CREATE CONSTRAINT `overrule_decision_id` FOR (n:`Decision`) REQUIRE (n.`id`) IS UNIQUE;
CREATE CONSTRAINT `overrule_incident_id` FOR (n:`Incident`) REQUIRE (n.`id`) IS UNIQUE;
CREATE CONSTRAINT `overrule_lesson_id` FOR (n:`Lesson`) REQUIRE (n.`id`) IS UNIQUE;
CREATE CONSTRAINT `overrule_source_id` FOR (n:`Source`) REQUIRE (n.`id`) IS UNIQUE;
CREATE CONSTRAINT `overrule_task_id` FOR (n:`Task`) REQUIRE (n.`id`) IS UNIQUE;
