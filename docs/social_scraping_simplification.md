# Social Media Scraping Simplification

## Overview

The social media scraping has been simplified to return only basic, normalized fields across all platforms. Complex computed engagement metrics have been removed to keep the implementation simple and reliable.

## Changes Made

### Removed Complex Fields

The following complex calculated fields have been **removed** from all social media scrapers:

- `posts_per_week` - Frequency of publication calculation
- `days_since_last_post` - Last activity date calculation  
- `median_views_per_follower` - Average engagement per follower
- `comments_per_follower` - Average comments per follower
- `average_engagement` - Overall engagement rate calculations
- `post_frequency_norm` - Normalized posting frequency

### Retained Basic Fields

The following **basic fields** are still returned and normalized across all platforms:

#### Instagram
- `username` - Instagram handle
- `profile_id` - Instagram profile ID
- `full_name` - Display name
- `is_verified` - Verification status
- `is_private` - Privacy setting
- `followers` - Follower count
- `following` - Following count
- `followers_following_ratio` - Simple ratio calculation
- `bio_link_domains` - Domains from bio links

#### Facebook
- `page_title` - Page name
- `page_id` - Facebook page ID
- `page_url` - Public page URL
- `likes` - Page likes count
- `followers` - Page followers count
- `talking_about` - "Talking about this" metric
- `were_here` - "Were here" metric
- `slogan_or_bio` - Page description

#### X/Twitter
- `username` - Twitter handle
- `display_name` - Display name
- `verified` - Verification status
- `followers` - Follower count
- `following` - Following count
- `description` - Bio description
- `profile_url` - Public profile URL
- `id` - Twitter user ID
- `likes_count` - Total likes count
- `listed_count` - Listed count
- `statuses_count` - Tweet count
- `location` - Location field
- `media_count` - Media count

#### LinkedIn
- `company_name` - Company name
- `linkedin_universal_name` - LinkedIn handle
- `linkedin_url` - Public LinkedIn URL
- `website_domain` - Company website domain
- `industry` - Industry classification
- `company_size_employees` - Employee count range
- `followers` - Company followers
- `tagline` - Company tagline
- `about_length` - About section length
- `hq` - Headquarters info
- `recent_updates_count` - Recent updates count

## Impact on Application

### Updated Components

1. **Social Media Scrapers** - All simplified to return basic fields only
2. **DTOs and Schemas** - Removed `post_frequency_norm` from response models
3. **Use Cases** - Updated to not expect complex engagement fields
4. **Services** - Simplified feature engineering and scoring without complex social metrics
5. **Agent Tools** - Updated to display only basic social information

### Database/Storage

The `digital_footprint` entity has been updated to remove the `post_frequency` field. This change may require database migration if the field was previously stored.

### Frontend Impact

The frontend should be updated to:

1. **Remove UI elements** that display complex engagement metrics
2. **Update social reputation displays** to use only basic metrics (followers, verification status)
3. **Simplify social analytics dashboards** to show basic information only
4. **Update API consumption** to not expect complex engagement fields

### API Changes

- `POST /credit-applications/{id}/social/scrape` response no longer includes `post_frequency_norm`
- Social reputation processing now focuses on basic metrics only
- Agent responses about social media will be simpler and more reliable

## Benefits

1. **Reliability** - No complex calculations that can fail with edge cases
2. **Speed** - Faster scraping without heavy computation
3. **Consistency** - Normalized basic fields across all platforms
4. **Maintenance** - Simpler code that's easier to maintain and debug
5. **Scalability** - Basic data is more stable and less prone to upstream API changes

## Migration Notes

If you need to update existing systems:

1. Remove references to complex engagement fields in frontend code
2. Update API consumers to not expect `post_frequency_norm` and similar fields
3. Simplify dashboards and reports to use basic social metrics
4. Consider database migration to remove unused columns

## Example Response

```json
{
  "platform": "instagram",
  "identifier": "company_handle",
  "ok": true,
  "error": null,
  "data": {
    "username": "company_handle",
    "profile_id": "12345",
    "full_name": "Company Name",
    "is_verified": true,
    "is_private": false,
    "followers": 5000,
    "following": 150,
    "followers_following_ratio": 33.33,
    "bio_link_domains": ["company.com"]
  }
}
```
