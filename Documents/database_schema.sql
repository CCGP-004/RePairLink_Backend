-- RePairLink database schema (PostgreSQL)
-- Generated from the Alembic migrations with: alembic upgrade head --sql
-- For reference only: create the real database with `alembic upgrade head`.

BEGIN;

CREATE TABLE alembic_version (
    version_num VARCHAR(32) NOT NULL, 
    CONSTRAINT alembic_version_pkc PRIMARY KEY (version_num)
);

-- Running upgrade  -> 49c05bc9381a

CREATE TABLE service_categories (
    category_id SERIAL NOT NULL, 
    name VARCHAR(100) NOT NULL, 
    description VARCHAR(500), 
    CONSTRAINT pk_service_categories PRIMARY KEY (category_id)
);

CREATE UNIQUE INDEX ix_service_categories_name ON service_categories (name);

CREATE TABLE towns (
    town_id SERIAL NOT NULL, 
    name VARCHAR(100) NOT NULL, 
    latitude FLOAT NOT NULL, 
    longitude FLOAT NOT NULL, 
    CONSTRAINT pk_towns PRIMARY KEY (town_id)
);

CREATE UNIQUE INDEX ix_towns_name ON towns (name);

CREATE TABLE users (
    user_id SERIAL NOT NULL, 
    full_name VARCHAR(120) NOT NULL, 
    email VARCHAR(255) NOT NULL, 
    phone VARCHAR(20) NOT NULL, 
    password_hash VARCHAR(255) NOT NULL, 
    role VARCHAR(20) NOT NULL, 
    is_active BOOLEAN DEFAULT true NOT NULL, 
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    CONSTRAINT pk_users PRIMARY KEY (user_id)
);

CREATE UNIQUE INDEX ix_users_email ON users (email);

CREATE INDEX ix_users_role ON users (role);

CREATE TABLE admin_logs (
    log_id SERIAL NOT NULL, 
    admin_id INTEGER, 
    action VARCHAR(100) NOT NULL, 
    target_type VARCHAR(50) NOT NULL, 
    target_id INTEGER NOT NULL, 
    details TEXT, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    CONSTRAINT pk_admin_logs PRIMARY KEY (log_id), 
    CONSTRAINT fk_admin_logs_admin_id_users FOREIGN KEY(admin_id) REFERENCES users (user_id) ON DELETE SET NULL
);

CREATE INDEX ix_admin_logs_admin_id ON admin_logs (admin_id);

CREATE TABLE inquiries (
    inquiry_id SERIAL NOT NULL, 
    user_id INTEGER NOT NULL, 
    handled_by INTEGER, 
    subject VARCHAR(200) NOT NULL, 
    message TEXT NOT NULL, 
    status VARCHAR(20) NOT NULL, 
    admin_response TEXT, 
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    CONSTRAINT pk_inquiries PRIMARY KEY (inquiry_id), 
    CONSTRAINT fk_inquiries_handled_by_users FOREIGN KEY(handled_by) REFERENCES users (user_id) ON DELETE SET NULL, 
    CONSTRAINT fk_inquiries_user_id_users FOREIGN KEY(user_id) REFERENCES users (user_id) ON DELETE CASCADE
);

CREATE INDEX ix_inquiries_status ON inquiries (status);

CREATE INDEX ix_inquiries_user_id ON inquiries (user_id);

CREATE TABLE service_providers (
    provider_id SERIAL NOT NULL, 
    user_id INTEGER NOT NULL, 
    town_id INTEGER, 
    business_name VARCHAR(150) NOT NULL, 
    provider_type VARCHAR(20) NOT NULL, 
    description TEXT, 
    address VARCHAR(255), 
    supports_home_visit BOOLEAN NOT NULL, 
    supports_shop_visit BOOLEAN NOT NULL, 
    latitude FLOAT, 
    longitude FLOAT, 
    avg_rating NUMERIC(3, 2) DEFAULT '0' NOT NULL, 
    review_count INTEGER DEFAULT '0' NOT NULL, 
    is_verified BOOLEAN DEFAULT false NOT NULL, 
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    CONSTRAINT pk_service_providers PRIMARY KEY (provider_id), 
    CONSTRAINT fk_service_providers_town_id_towns FOREIGN KEY(town_id) REFERENCES towns (town_id) ON DELETE SET NULL, 
    CONSTRAINT fk_service_providers_user_id_users FOREIGN KEY(user_id) REFERENCES users (user_id) ON DELETE CASCADE, 
    CONSTRAINT uq_service_providers_user_id UNIQUE (user_id)
);

CREATE INDEX ix_service_providers_latitude ON service_providers (latitude);

CREATE INDEX ix_service_providers_longitude ON service_providers (longitude);

CREATE INDEX ix_service_providers_town_id ON service_providers (town_id);

CREATE TABLE provider_services (
    provider_service_id SERIAL NOT NULL, 
    provider_id INTEGER NOT NULL, 
    category_id INTEGER NOT NULL, 
    price_min NUMERIC(10, 2) NOT NULL, 
    price_max NUMERIC(10, 2) NOT NULL, 
    CONSTRAINT pk_provider_services PRIMARY KEY (provider_service_id), 
    CONSTRAINT ck_provider_services_price_range_valid CHECK (price_max >= price_min), 
    CONSTRAINT ck_provider_services_price_min_non_negative CHECK (price_min >= 0), 
    CONSTRAINT fk_provider_services_category_id_service_categories FOREIGN KEY(category_id) REFERENCES service_categories (category_id) ON DELETE RESTRICT, 
    CONSTRAINT fk_provider_services_provider_id_service_providers FOREIGN KEY(provider_id) REFERENCES service_providers (provider_id) ON DELETE CASCADE, 
    CONSTRAINT uq_provider_service UNIQUE (provider_id, category_id)
);

CREATE INDEX ix_provider_services_category_id ON provider_services (category_id);

CREATE INDEX ix_provider_services_provider_id ON provider_services (provider_id);

CREATE TABLE service_requests (
    request_id SERIAL NOT NULL, 
    customer_id INTEGER NOT NULL, 
    provider_id INTEGER NOT NULL, 
    category_id INTEGER NOT NULL, 
    town_id INTEGER, 
    fulfillment_mode VARCHAR(20) NOT NULL, 
    location_source VARCHAR(20) NOT NULL, 
    latitude FLOAT, 
    longitude FLOAT, 
    address VARCHAR(255), 
    is_emergency BOOLEAN DEFAULT false NOT NULL, 
    description TEXT NOT NULL, 
    status VARCHAR(20) NOT NULL, 
    rejection_reason VARCHAR(500), 
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    CONSTRAINT pk_service_requests PRIMARY KEY (request_id), 
    CONSTRAINT fk_service_requests_category_id_service_categories FOREIGN KEY(category_id) REFERENCES service_categories (category_id) ON DELETE RESTRICT, 
    CONSTRAINT fk_service_requests_customer_id_users FOREIGN KEY(customer_id) REFERENCES users (user_id) ON DELETE CASCADE, 
    CONSTRAINT fk_service_requests_provider_id_service_providers FOREIGN KEY(provider_id) REFERENCES service_providers (provider_id) ON DELETE CASCADE, 
    CONSTRAINT fk_service_requests_town_id_towns FOREIGN KEY(town_id) REFERENCES towns (town_id) ON DELETE SET NULL
);

CREATE INDEX ix_service_requests_customer_id ON service_requests (customer_id);

CREATE INDEX ix_service_requests_provider_id ON service_requests (provider_id);

CREATE INDEX ix_service_requests_status ON service_requests (status);

CREATE TABLE inspection_fees (
    fee_id SERIAL NOT NULL, 
    request_id INTEGER NOT NULL, 
    provider_id INTEGER NOT NULL, 
    amount NUMERIC(10, 2) NOT NULL, 
    reason VARCHAR(500) NOT NULL, 
    is_multi_day_job BOOLEAN NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    CONSTRAINT pk_inspection_fees PRIMARY KEY (fee_id), 
    CONSTRAINT ck_inspection_fees_amount_positive CHECK (amount > 0), 
    CONSTRAINT fk_inspection_fees_provider_id_service_providers FOREIGN KEY(provider_id) REFERENCES service_providers (provider_id) ON DELETE CASCADE, 
    CONSTRAINT fk_inspection_fees_request_id_service_requests FOREIGN KEY(request_id) REFERENCES service_requests (request_id) ON DELETE CASCADE
);

CREATE INDEX ix_inspection_fees_request_id ON inspection_fees (request_id);

CREATE TABLE notifications (
    notification_id SERIAL NOT NULL, 
    user_id INTEGER NOT NULL, 
    request_id INTEGER, 
    type VARCHAR(50) NOT NULL, 
    message VARCHAR(500) NOT NULL, 
    is_read BOOLEAN DEFAULT false NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    CONSTRAINT pk_notifications PRIMARY KEY (notification_id), 
    CONSTRAINT fk_notifications_request_id_service_requests FOREIGN KEY(request_id) REFERENCES service_requests (request_id) ON DELETE CASCADE, 
    CONSTRAINT fk_notifications_user_id_users FOREIGN KEY(user_id) REFERENCES users (user_id) ON DELETE CASCADE
);

CREATE INDEX ix_notifications_user_unread ON notifications (user_id, is_read);

CREATE TABLE reports (
    report_id SERIAL NOT NULL, 
    request_id INTEGER, 
    reporter_id INTEGER NOT NULL, 
    provider_id INTEGER NOT NULL, 
    handled_by INTEGER, 
    reason TEXT NOT NULL, 
    status VARCHAR(20) NOT NULL, 
    resolution_note TEXT, 
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    CONSTRAINT pk_reports PRIMARY KEY (report_id), 
    CONSTRAINT fk_reports_handled_by_users FOREIGN KEY(handled_by) REFERENCES users (user_id) ON DELETE SET NULL, 
    CONSTRAINT fk_reports_provider_id_service_providers FOREIGN KEY(provider_id) REFERENCES service_providers (provider_id) ON DELETE CASCADE, 
    CONSTRAINT fk_reports_reporter_id_users FOREIGN KEY(reporter_id) REFERENCES users (user_id) ON DELETE CASCADE, 
    CONSTRAINT fk_reports_request_id_service_requests FOREIGN KEY(request_id) REFERENCES service_requests (request_id) ON DELETE SET NULL
);

CREATE INDEX ix_reports_provider_id ON reports (provider_id);

CREATE INDEX ix_reports_reporter_id ON reports (reporter_id);

CREATE INDEX ix_reports_status ON reports (status);

CREATE TABLE reviews (
    review_id SERIAL NOT NULL, 
    request_id INTEGER NOT NULL, 
    customer_id INTEGER NOT NULL, 
    provider_id INTEGER NOT NULL, 
    rating INTEGER NOT NULL, 
    comment TEXT, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    CONSTRAINT pk_reviews PRIMARY KEY (review_id), 
    CONSTRAINT ck_reviews_rating_range CHECK (rating BETWEEN 1 AND 5), 
    CONSTRAINT fk_reviews_customer_id_users FOREIGN KEY(customer_id) REFERENCES users (user_id) ON DELETE CASCADE, 
    CONSTRAINT fk_reviews_provider_id_service_providers FOREIGN KEY(provider_id) REFERENCES service_providers (provider_id) ON DELETE CASCADE, 
    CONSTRAINT fk_reviews_request_id_service_requests FOREIGN KEY(request_id) REFERENCES service_requests (request_id) ON DELETE CASCADE, 
    CONSTRAINT uq_reviews_request_id UNIQUE (request_id)
);

CREATE INDEX ix_reviews_provider_id ON reviews (provider_id);

INSERT INTO alembic_version (version_num) VALUES ('49c05bc9381a') RETURNING alembic_version.version_num;

COMMIT;

