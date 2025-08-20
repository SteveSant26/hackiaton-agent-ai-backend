from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Optional

from application.mixins.logging_mixin import LoggingMixin
from domain.entities.company import CompanyEntity
from domain.entities.social_footprint import SocialFootprint
from domain.interfaces.digital_reputation_service import IDigitalReputationService


@dataclass
class ReputationWeights:
    """Pesos para el cálculo de reputación digital."""
    followers_weight: float = 0.5
    engagement_weight: float = 0.3
    verification_weight: float = 0.2
    
    def __post_init__(self):
        total = self.followers_weight + self.engagement_weight + self.verification_weight
        if abs(total - 1.0) > 1e-6:
            raise ValueError("La suma de los pesos debe ser 1.0")


@dataclass
class ReputationResult:
    """Resultado del cálculo de reputación digital."""
    score: float
    label: str
    platforms: List[str]
    followers_total: int
    engagement_total: int
    verified_count: int


class DigitalReputationService(LoggingMixin, IDigitalReputationService):
    """
    Servicio para normalizar, agregar y calcular la reputación digital de una empresa
    a partir de los resultados de los scrappers de redes sociales.
    """
    
    def __init__(self, weights: Optional[ReputationWeights] = None):
        """
        Inicializa el servicio con pesos configurables.
        
        Args:
            weights: Pesos para el cálculo. Si es None, usa valores por defecto.
        """
        self.weights = weights or ReputationWeights()
        self.logger.info("DigitalReputationService initialized with weights: %s", self.weights)

    def calculate_reputation(self, footprints: List[SocialFootprint]) -> ReputationResult:
        """
        Calcula la reputación digital a partir de los footprints de redes sociales.
        
        Args:
            footprints: Lista de SocialFootprint de diferentes plataformas
            
        Returns:
            ReputationResult con score, label y métricas agregadas
        """
        if not footprints:
            self.logger.warning("No social footprints provided for reputation calculation")
            return ReputationResult(
                score=0.0,
                label="Sin datos",
                platforms=[],
                followers_total=0,
                engagement_total=0,
                verified_count=0
            )
        
        self.logger.info("Calculating reputation for %d social footprints", len(footprints))
        
        # Extraer métricas agregadas
        followers_total = self._extract_followers(footprints)
        engagement_total = self._extract_engagement(footprints)
        verified_count = self._count_verified(footprints)
        platforms = self._extract_platforms(footprints)
        
        # Calcular scores normalizados
        followers_score = self._normalize_followers(followers_total)
        engagement_score = self._normalize_engagement(engagement_total)
        verification_score = self._normalize_verification(verified_count, len(platforms))
        
        # Score final ponderado
        final_score = self._calculate_weighted_score(
            followers_score, engagement_score, verification_score
        )
        
        # Generar etiqueta
        label = self._generate_label(final_score)
        
        result = ReputationResult(
            score=final_score,
            label=label,
            platforms=platforms,
            followers_total=followers_total,
            engagement_total=engagement_total,
            verified_count=verified_count
        )
        
        self.logger.info(
            "Reputation calculated: score=%.4f, label=%s, platforms=%s",
            final_score, label, platforms
        )
        
        return result

    def _extract_followers(self, footprints: List[SocialFootprint]) -> int:
        """Extrae y suma los seguidores de todos los footprints."""
        followers_total = 0
        
        for fp in footprints:
            if not fp.ok or not fp.data:
                continue
                
            data = fp.data
            followers_value = (
                data.get("followers_count") or 
                data.get("followers") or 
                data.get("follower_count")
            )
            
            if followers_value:
                try:
                    followers_total += int(followers_value)
                except (ValueError, TypeError) as e:
                    self.logger.warning(
                        "Could not parse followers value '%s' from %s: %s",
                        followers_value, fp.platform, e
                    )
        
        return followers_total

    def _extract_engagement(self, footprints: List[SocialFootprint]) -> int:
        """Extrae y suma métricas de engagement de todos los footprints."""
        engagement_total = 0
        
        for fp in footprints:
            if not fp.ok or not fp.data:
                continue
                
            engagement_total += self._get_platform_engagement(fp)
        
        return engagement_total

    def _get_platform_engagement(self, fp: SocialFootprint) -> int:
        """Obtiene engagement específico por plataforma."""
        data = fp.data
        engagement = 0
        
        if fp.platform == "instagram":
            engagement += self._get_instagram_engagement(data)
        elif fp.platform == "x":
            engagement += self._get_x_engagement(data)
        elif fp.platform == "facebook":
            engagement += self._get_facebook_engagement(data)
        elif fp.platform == "linkedin":
            engagement += self._get_linkedin_engagement(data)
        
        return engagement

    def _get_instagram_engagement(self, data: Dict[str, Any]) -> int:
        """Calcula engagement de Instagram."""
        engagement = 0
        posts = data.get("posts") or []
        
        for post in posts:
            if isinstance(post, dict):
                engagement += post.get("like_count", 0)
                engagement += post.get("comment_count", 0)
        
        return engagement

    def _get_x_engagement(self, data: Dict[str, Any]) -> int:
        """Calcula engagement de X/Twitter."""
        return data.get("statuses_count", 0) + data.get("likes_count", 0)

    def _get_facebook_engagement(self, data: Dict[str, Any]) -> int:
        """Calcula engagement de Facebook."""
        likes = data.get("likes", 0)
        talking_about = data.get("talking_about", 0)
        return likes + talking_about

    def _get_linkedin_engagement(self, data: Dict[str, Any]) -> int:
        """Calcula engagement de LinkedIn."""
        return data.get("recent_updates_count", 0)

    def _count_verified(self, footprints: List[SocialFootprint]) -> int:
        """Cuenta cuántas plataformas tienen verificación."""
        verified_count = 0
        
        for fp in footprints:
            if not fp.ok or not fp.data:
                continue
                
            data = fp.data
            is_verified = (
                data.get("is_verified") or 
                data.get("verified") or 
                data.get("is_blue_verified")
            )
            
            if is_verified:
                verified_count += 1
        
        return verified_count

    def _extract_platforms(self, footprints: List[SocialFootprint]) -> List[str]:
        """Extrae lista de plataformas únicas."""
        platforms = set()
        
        for fp in footprints:
            if fp.ok:
                platforms.add(fp.platform)
        
        return sorted(platforms)

    def _normalize_followers(self, followers_total: int, max_followers: int = 100000) -> float:
        """Normaliza el total de seguidores a un score entre 0 y 1."""
        if followers_total <= 0:
            return 0.0
        return min(1.0, followers_total / max_followers)

    def _normalize_engagement(self, engagement_total: int, max_engagement: int = 50000) -> float:
        """Normaliza el engagement total a un score entre 0 y 1."""
        if engagement_total <= 0:
            return 0.0
        return min(1.0, engagement_total / max_engagement)

    def _normalize_verification(self, verified_count: int, total_platforms: int) -> float:
        """Normaliza la verificación como proporción de plataformas verificadas."""
        if total_platforms <= 0:
            return 0.0
        return verified_count / total_platforms

    def _calculate_weighted_score(
        self, followers_score: float, engagement_score: float, verification_score: float
    ) -> float:
        """Calcula el score final ponderado."""
        score = (
            self.weights.followers_weight * followers_score +
            self.weights.engagement_weight * engagement_score +
            self.weights.verification_weight * verification_score
        )
        return round(score, 4)

    def _generate_label(self, score: float) -> str:
        """Genera etiqueta basada en el score."""
        if score >= 0.8:
            return "Excelente"
        elif score >= 0.6:
            return "Buena"
        elif score >= 0.4:
            return "Regular"
        else:
            return "Baja"

    def update_company_reputation(self, company_entity: CompanyEntity, result: ReputationResult) -> CompanyEntity:
        """
        Actualiza la entidad de empresa con los resultados de reputación digital.
        
        Args:
            company_entity: Entidad de empresa a actualizar
            result: Resultado del cálculo de reputación
            
        Returns:
            CompanyEntity actualizada
        """
        if not isinstance(company_entity, CompanyEntity):
            raise ValueError("company_entity debe ser una instancia de CompanyEntity")
        
        company_entity.social_reputation_score = result.score
        company_entity.social_reputation_label = result.label
        
        self.logger.info(
            "Updated company %s reputation: score=%.4f, label=%s",
            company_entity.business_name or company_entity.tax_id,
            result.score,
            result.label
        )
        
        return company_entity


__all__ = ["DigitalReputationService", "ReputationWeights", "ReputationResult"]
