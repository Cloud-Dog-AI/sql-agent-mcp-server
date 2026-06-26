-- Generic Test Data for LLM Testing Framework
-- Purpose: Populate test database with generic, dataset-agnostic data

-- Insert Entities
INSERT INTO entities (id, name, type) VALUES
(1, 'Entity1', 'TypeA'),
(2, 'Entity2', 'TypeA'),
(3, 'Entity3', 'TypeB'),
(4, 'Entity4', 'TypeB'),
(5, 'Entity5', 'TypeC'),
(6, 'Entity6', 'TypeC'),
(7, 'Entity7', 'TypeA'),
(8, 'Entity8', 'TypeB'),
(9, 'Entity9', 'TypeC'),
(10, 'Entity10', 'TypeA');

-- Insert Metrics
INSERT INTO metrics (entity_id, metric_name, metric_value, year) VALUES
(1, 'metric_a', 85.5, 2023),
(1, 'metric_b', 72.3, 2023),
(1, 'metric_a', 87.2, 2024),
(1, 'metric_b', 74.1, 2024),
(2, 'metric_a', 65.8, 2023),
(2, 'metric_b', 58.4, 2023),
(2, 'metric_a', 68.1, 2024),
(2, 'metric_b', 60.2, 2024),
(3, 'metric_a', 92.7, 2023),
(3, 'metric_c', 45.6, 2023),
(3, 'metric_a', 94.3, 2024),
(3, 'metric_c', 47.8, 2024),
(4, 'metric_a', 55.2, 2023),
(4, 'metric_c', 38.9, 2023),
(4, 'metric_a', 57.6, 2024),
(4, 'metric_c', 40.1, 2024),
(5, 'metric_b', 88.4, 2023),
(5, 'metric_c', 52.3, 2023),
(5, 'metric_b', 90.1, 2024),
(5, 'metric_c', 54.7, 2024),
(6, 'metric_b', 42.7, 2023),
(6, 'metric_c', 29.5, 2023),
(6, 'metric_b', 44.3, 2024),
(6, 'metric_c', 31.2, 2024),
(7, 'metric_a', 78.9, 2023),
(7, 'metric_b', 66.2, 2023),
(7, 'metric_a', 80.5, 2024),
(7, 'metric_b', 68.7, 2024),
(8, 'metric_a', 48.3, 2023),
(8, 'metric_c', 35.8, 2023),
(8, 'metric_a', 50.1, 2024),
(8, 'metric_c', 37.4, 2024),
(9, 'metric_b', 95.6, 2023),
(9, 'metric_c', 61.4, 2023),
(9, 'metric_b', 97.2, 2024),
(9, 'metric_c', 63.8, 2024),
(10, 'metric_a', 71.4, 2023),
(10, 'metric_b', 59.8, 2023),
(10, 'metric_a', 73.6, 2024),
(10, 'metric_b', 62.1, 2024);

-- Insert Attributes
INSERT INTO attributes (entity_id, attribute_name, attribute_value) VALUES
(1, 'attr_1', 'value_a'),
(1, 'attr_2', 'value_x'),
(2, 'attr_1', 'value_b'),
(2, 'attr_2', 'value_y'),
(3, 'attr_1', 'value_c'),
(3, 'attr_3', 'value_p'),
(4, 'attr_1', 'value_d'),
(4, 'attr_3', 'value_q'),
(5, 'attr_2', 'value_z'),
(5, 'attr_3', 'value_r'),
(6, 'attr_2', 'value_w'),
(6, 'attr_3', 'value_s'),
(7, 'attr_1', 'value_e'),
(7, 'attr_2', 'value_v'),
(8, 'attr_1', 'value_f'),
(8, 'attr_3', 'value_t'),
(9, 'attr_2', 'value_u'),
(9, 'attr_3', 'value_o'),
(10, 'attr_1', 'value_g'),
(10, 'attr_2', 'value_n');

-- Insert Relationships
INSERT INTO relationships (entity_id_1, entity_id_2, relationship_type) VALUES
(1, 2, 'related_to'),
(1, 3, 'part_of'),
(2, 4, 'related_to'),
(3, 5, 'related_to'),
(4, 6, 'part_of'),
(5, 7, 'related_to'),
(6, 8, 'related_to'),
(7, 9, 'part_of'),
(8, 10, 'related_to'),
(9, 1, 'related_to'),
(10, 2, 'part_of');

